
from datetime import datetime, timedelta, timezone

import pytest

from app.database import init_db, save_transaction, connection
from app.schemas import TransactionRequest
from app.services.rag import RuleKnowledgeBase
from app.services.rule_engine import evaluate_transaction


@pytest.fixture(autouse=True)
def clean_test_data():
    """Create schema and clean only test-owned data."""
    init_db()

    with connection() as conn:
        conn.execute(
            "DELETE FROM transactions WHERE account_number LIKE 'TEST-%'"
        )
        conn.execute(
            "DELETE FROM accounts WHERE account_number LIKE 'TEST-%'"
        )

    yield

    with connection() as conn:
        conn.execute(
            "DELETE FROM transactions WHERE account_number LIKE 'TEST-%'"
        )
        conn.execute(
            "DELETE FROM accounts WHERE account_number LIKE 'TEST-%'"
        )


def ensure_test_account(account_number):
    """Create an account before inserting its transactions."""
    now = datetime.now(timezone.utc).isoformat()

    with connection() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO accounts
            (account_number, customer_name, balance, registered_country,
             account_type, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                account_number,
                "Test Customer",
                500000.0,
                "IN",
                "SAVINGS",
                now,
            ),
        )


def tx(
    transaction_id,
    amount,
    transaction_type="CREDIT",
    channel="ONLINE",
    *,
    account_number="TEST-DEFAULT",
    timestamp=None,
):
    """Create a valid transaction and ensure its account exists."""
    ensure_test_account(account_number)

    return TransactionRequest(
        transaction_id=transaction_id,
        account_number=account_number,
        amount=amount,
        transaction_type=transaction_type,
        channel=channel,
        timestamp=timestamp or datetime.now(timezone.utc),
    )


@pytest.fixture
def knowledge_base():
    return RuleKnowledgeBase("knowledge_base/rules.json")


def test_knowledge_base_contains_six_assignment_rules(knowledge_base):
    assert [r["name"] for r in knowledge_base.rules] == [
        "High-value transaction",
        "Large cash deposit",
        "Large cash withdrawal",
        "Multiple transactions below threshold",
        "Sudden increase in transaction value",
        "Unusual transaction frequency",
    ]


def test_large_cash_deposit_rule(knowledge_base):
    current_tx = tx(
        "T-CASH-IN",
        75000,
        transaction_type="CREDIT",
        channel="CASH",
    )

    _, _, _, violations = evaluate_transaction(
        current_tx, knowledge_base
    )

    assert "FR-002" in {v.rule_id for v in violations}


def test_large_cash_withdrawal_rule(knowledge_base):
    current_tx = tx(
        "T-CASH-OUT",
        75000,
        transaction_type="DEBIT",
        channel="CASH",
    )

    _, _, _, violations = evaluate_transaction(
        current_tx, knowledge_base
    )

    assert "FR-003" in {v.rule_id for v in violations}


def test_sudden_increase_rule(knowledge_base):
    now = datetime.now(timezone.utc)
    test_account = "TEST-FR005-001"

    historical_amounts = [2500, 3000, 3500]

    for i, amount in enumerate(historical_amounts):
        historical_tx = tx(
            f"T-HISTORY-{i}",
            amount,
            account_number=test_account,
            timestamp=now - timedelta(days=i + 1),
        )
        save_transaction(historical_tx)

    current_tx = tx(
        "T-SPIKE",
        25000,
        account_number=test_account,
        timestamp=now,
    )

    _, _, context, violations = evaluate_transaction(
        current_tx, knowledge_base
    )

    rule_ids = {v.rule_id for v in violations}

    print("Historical average:", context["historical_average"])
    print("Detected rules:", rule_ids)

    assert context["historical_average"] == pytest.approx(3000)
    assert "FR-005" in rule_ids


def test_below_threshold_pattern_rule(knowledge_base):
    now = datetime.now(timezone.utc)
    test_account = "TEST-FR004-001"

    for i in range(3):
        historical_tx = tx(
            f"T-STRUCT-{i}",
            90000,
            transaction_type="CREDIT",
            channel="CASH",
            account_number=test_account,
            timestamp=now - timedelta(hours=i + 1),
        )
        save_transaction(historical_tx)

    current_tx = tx(
        "T-STRUCT-CURRENT",
        5000,
        transaction_type="CREDIT",
        channel="ONLINE",
        account_number=test_account,
        timestamp=now,
    )

    _, _, _, violations = evaluate_transaction(
        current_tx, knowledge_base
    )

    assert "FR-004" in {v.rule_id for v in violations}


def test_unusual_frequency_includes_current_transaction(knowledge_base):
    now = datetime.now(timezone.utc)
    test_account = "TEST-FR006-001"

    for i in range(5):
        historical_tx = tx(
            f"T-VELOCITY-{i}",
            1000,
            account_number=test_account,
            timestamp=now - timedelta(minutes=i + 1),
        )
        save_transaction(historical_tx)

    current_tx = tx(
        "T-VELOCITY-CURRENT",
        1200,
        account_number=test_account,
        timestamp=now,
    )

    _, _, _, violations = evaluate_transaction(
        current_tx, knowledge_base
    )

    assert "FR-006" in {v.rule_id for v in violations}
