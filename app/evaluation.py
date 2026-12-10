
"""Agent evaluation.
Run: python -m app.evaluation
"""

import asyncio
import json
from datetime import datetime, timezone

from app.database import init_db
from app.schemas import TransactionRequest, ExplainRequest, RuleViolation
from app.services.rag import RuleKnowledgeBase
from app.agents.finder import SuspiciousTransactionFinder
from app.agents.explainer import SuspiciousTransactionExplainer
from app.services.mcp_client import MCPRuleClient
from app.config import get_settings


def calculate_metrics(results):
    tp = fp = tn = fn = 0

    for result in results:
        expected = result["expected"]
        actual = result["actual"]

        if expected and actual:
            tp += 1
        elif not expected and actual:
            fp += 1
        elif not expected and not actual:
            tn += 1
        else:
            fn += 1

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    total = tp + fp + tn + fn
    accuracy = (tp + tn) / total if total else 0

    return {
        "confusion_matrix": {
            "true_positive": tp,
            "false_positive": fp,
            "true_negative": tn,
            "false_negative": fn
        },
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "accuracy": round(accuracy, 4)
    }


def evaluate_finder():
    init_db()

    kb = RuleKnowledgeBase(get_settings().rules_path)
    agent = SuspiciousTransactionFinder(kb)

    now = datetime.now(timezone.utc)

    cases = [
        (
            TransactionRequest(
                transaction_id="EVAL-LOW",
                account_number="ACCT1001",
                amount=1000,
                timestamp=now,
                beneficiary_id="KNOWN-MERCHANT"
            ),
            False
        ),
        (
            TransactionRequest(
                transaction_id="EVAL-HIGH",
                account_number="ACCT1001",
                amount=250000,
                timestamp=now,
                beneficiary_id="NEW-BENEFICIARY"
            ),
            True
        )
    ]

    results = []

    for tx, expected in cases:
        output = agent.run(tx)

        actual = output["suspicious"]

        results.append({
            "case": tx.transaction_id,
            "expected": expected,
            "actual": actual,
            "pass": actual == expected,
            "risk_score": output.get("risk_score"),
            "risk_level": output.get("risk_level"),
            "violated_rules": output.get("violated_rules", [])
        })

    return {
        "total_cases": len(results),
        "passed": sum(r["pass"] for r in results),
        "failed": sum(not r["pass"] for r in results),
        "case_results": results,
        "metrics": calculate_metrics(results)
    }


async def evaluate_explainer():
    kb = RuleKnowledgeBase(get_settings().rules_path)

    agent = SuspiciousTransactionExplainer(
        kb,
        MCPRuleClient()
    )

    req = ExplainRequest(
        transaction_id="EVAL-EXPLAIN",
        account_number="ACCT1001",
        amount=200000,
        violated_rules=[
            RuleViolation(
                rule_id="FR-001",
                rule_name="High-value transaction",
                severity="HIGH",
                evidence="Amount exceeded configured threshold"
            )
        ]
    )

    response = await agent.run(req)

    explanation = response.get("explanation", "")
    rule_explanations = response.get("rule_explanations", [])

    returned_rule_ids = [
        item.get("rule_id")
        for item in rule_explanations
    ]

    expected_rule_id = "FR-001"

    checks = {
        "has_explanation": bool(explanation.strip()),
        "correct_rule_reference": expected_rule_id in returned_rule_ids,
        "has_investigation_checklist": bool(
            response.get("investigation_checklist")
        ),
        "mcp_payload_minimized": response.get(
            "privacy", {}
        ).get("mcp_payload_minimized") is True,
        "account_number_not_reported_as_shared": response.get(
            "privacy", {}
        ).get("account_number_shared_with_mcp") is False
    }

    return {
        "checks": checks,
        "passed": sum(checks.values()),
        "total_checks": len(checks),
        "explanation_preview": explanation[:300]
    }


async def run_evaluation():
    finder_result = evaluate_finder()
    explainer_result = await evaluate_explainer()

    return {
        "evaluation_summary": {
            "finder_cases_passed": finder_result["passed"],
            "finder_cases_total": finder_result["total_cases"],
            "explainer_checks_passed": explainer_result["passed"],
            "explainer_checks_total": explainer_result["total_checks"]
        },
        "finder": finder_result,
        "explainer": explainer_result
    }


if __name__ == "__main__":
    report = asyncio.run(run_evaluation())

    print(json.dumps(report, indent=2, default=str))

    with open("evaluation_report.json", "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, default=str)

    print("\nEvaluation report saved to evaluation_report.json")
