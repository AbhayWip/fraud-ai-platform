from datetime import timedelta
from statistics import mean

from app import database
from app.schemas import RuleViolation, TransactionRequest
from app.services.rag import RuleKnowledgeBase


def _is_cash(tx: TransactionRequest) -> bool:
    """Demo signal: cash is identified by channel=CASH or a cash keyword in remarks."""
    return tx.channel.strip().upper() == "CASH" or "cash" in (tx.remarks or "").lower()


def evaluate_transaction(tx: TransactionRequest, kb: RuleKnowledgeBase):
    print("DEBUG: RULE ENGINE REACHED", flush=True)
    account = database.get_account(tx.account_number)
    if not account:
        raise ValueError("Account not found")

    history = database.get_history(tx.account_number)
    historical_amounts = [float(row["amount"]) for row in history]
    historical_average = mean(historical_amounts) if historical_amounts else 0.0
    print("\n========== FRAUD DEBUG ==========")
    print("Account:", tx.account_number)
    print("Current amount:", tx.amount)
    print("History count:", len(history))
    print("Historical amounts:", historical_amounts)
    print("Historical average:", historical_average)

    fr005 = next(r for r in kb.rules if r["rule_id"] == "FR-005")
    print("FR-005 multiplier:", fr005["threshold_multiplier"])
    print("FR-005 threshold:", historical_average * fr005["threshold_multiplier"])
    print("================================\n")
    recent_count = database.count_recent(tx.account_number, tx.timestamp, 10)
    is_cash = _is_cash(tx)

    # FR-004 evaluates prior cash transactions in a 24-hour window. The current
    # transaction is not yet persisted, so it is added to the count explicitly.
    lookback_start = (tx.timestamp - timedelta(hours=24)).isoformat()
    structuring_rule = next(r for r in kb.rules if r["rule_id"] == "FR-004")
    reporting_threshold = float(structuring_rule["threshold"])
    lower_bound = reporting_threshold * 0.8
    near_threshold_prior = database.count_near_threshold_cash(
        tx.account_number, lookback_start, tx.timestamp.isoformat(), lower_bound, reporting_threshold
    )
    near_threshold_count = near_threshold_prior + int(
        is_cash and lower_bound <= float(tx.amount) < reporting_threshold
    )

    violations: list[RuleViolation] = []
    for rule in kb.rules:
        rule_id = rule["rule_id"]
        hit = False
        evidence = ""
        amount = float(tx.amount)

        if rule_id == "FR-001" and amount > rule["threshold"]:
            hit = True
            evidence = f"Transaction amount {tx.currency} {amount:.2f} exceeded the configured threshold {rule['threshold']:.2f}."
        elif rule_id == "FR-002" and tx.transaction_type == "CREDIT" and is_cash and amount > rule["threshold"]:
            hit = True
            evidence = f"Cash deposit {tx.currency} {amount:.2f} exceeded the cash-deposit threshold {rule['threshold']:.2f}."
        elif rule_id == "FR-003" and tx.transaction_type == "DEBIT" and is_cash and amount > rule["threshold"]:
            hit = True
            evidence = f"Cash withdrawal {tx.currency} {amount:.2f} exceeded the cash-withdrawal threshold {rule['threshold']:.2f}."
        elif rule_id == "FR-004" and near_threshold_count >= rule["minimum_transactions"]:
            hit = True
            evidence = (f"{near_threshold_count} cash transactions in the last {rule['lookback_hours']} hours "
                        f"were between 80% and 100% of the {rule['threshold']:.2f} threshold.")
        elif rule_id == "FR-005" and historical_average > 0 and amount > historical_average * rule["threshold_multiplier"]:
            hit = True
            evidence = (f"Transaction amount {amount:.2f} exceeded {rule['threshold_multiplier']}x "
                        f"the historical average amount {historical_average:.2f}.")
        elif rule_id == "FR-006" and recent_count + 1 > rule["threshold"]:
            hit = True
            evidence = (f"{recent_count + 1} transactions including the current transaction were recorded "
                        f"in the preceding {rule['window_minutes']} minutes; configured limit is {rule['threshold']}.")

        if hit:
            violations.append(RuleViolation(
                rule_id=rule_id,
                rule_name=rule["name"],
                severity=rule["severity"],
                evidence=evidence,
            ))

    context = {
        "historical_average": historical_average,
        "recent_transaction_count": recent_count,
        "near_threshold_cash_transaction_count": near_threshold_count,
        "is_cash": is_cash,
    }
    return account, history, context, violations
