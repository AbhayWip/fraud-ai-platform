
from typing import TypedDict

from langgraph.graph import StateGraph, END

from app import database
from app.schemas import TransactionRequest
from app.services.rule_engine import evaluate_transaction
from app.services.rag import RuleKnowledgeBase
from app.services.telemetry import observe


class FinderState(TypedDict, total=False):
    transaction: TransactionRequest
    account: dict
    history: list[dict]
    context: dict
    violations: list
    retrieved_rules: list[dict]
    risk_score: int
    result: dict
    error: str


class SuspiciousTransactionFinder:

    def __init__(self, kb: RuleKnowledgeBase):
        self.kb = kb

        graph = StateGraph(FinderState)

        graph.add_node("load_and_evaluate", self.load_and_evaluate)
        graph.add_node("retrieve_rule_context", self.retrieve_rule_context)
        graph.add_node("build_assessment", self.build_assessment)

        graph.set_entry_point("load_and_evaluate")
        graph.add_edge("load_and_evaluate", "retrieve_rule_context")
        graph.add_edge("retrieve_rule_context", "build_assessment")
        graph.add_edge("build_assessment", END)

        self.graph = graph.compile()

    def load_and_evaluate(self, state: FinderState):
        account, history, context, violations = evaluate_transaction(
            state["transaction"], self.kb
        )

        return {
            "account": account,
            "history": history,
            "context": context,
            "violations": violations,
        }

    def retrieve_rule_context(self, state: FinderState):

        violations = state["violations"]

        # Evidence is used locally for retrieval, not sent to Langfuse.
        query = " ".join(
            f"{v.rule_id} {v.rule_name} {v.evidence}"
            for v in violations
        )

        with observe(
            "finder-rag-retrieval",
            {
                "violated_rule_ids": [v.rule_id for v in violations],
                "top_k": 5,
            },
        ) as span:

            docs = self.kb.retrieve(query, top_k=5) if query else []

            if span:
                span.update(
                    output={
                        "retrieved_rule_ids": [
                            item["rule_id"] for item in docs
                        ],
                        "retrieved_count": len(docs),
                    }
                )

        return {"retrieved_rules": docs}

    def build_assessment(self, state: FinderState):

        violations = state["violations"]

        weights = {
            "LOW": 10,
            "MEDIUM": 20,
            "HIGH": 30,
            "CRITICAL": 40,
        }

        score = min(
            100,
            sum(weights[v.severity] for v in violations)
        )

        risk = (
            "CRITICAL" if score >= 80
            else "HIGH" if score >= 50
            else "MEDIUM" if score >= 20
            else "LOW"
        )

        suspicious = bool(violations)

        retrieved = state.get("retrieved_rules", [])

        kb_refs = ", ".join(
            dict.fromkeys(item["rule_id"] for item in retrieved)
        )

        summary = (
            f"{len(violations)} configured fraud rule(s) were triggered. "
            + " ".join(
                f"{v.rule_id}: {v.evidence}"
                for v in violations
            )
        ) if suspicious else (
            "No configured fraud rules were triggered. "
            "This is not a guarantee that the transaction is safe."
        )

        if kb_refs:
            summary += f" Knowledge-base context retrieved for: {kb_refs}."

        result = {
            "suspicious": suspicious,
            "risk_level": risk,
            "risk_score": score,
            "violated_rules": [
                v.model_dump() for v in violations
            ],
            "investigation_summary": summary,
            "recommended_action": (
                "Route for analyst review and apply institution policy; "
                "do not automatically decline solely on this demo score."
                if suspicious else
                "Continue standard authorization controls and monitoring."
            ),
        }

        return {
            "risk_score": score,
            "result": result,
        }

    def run(self, transaction: TransactionRequest) -> dict:

        with observe(
            "suspicious-transaction-finder",
            {"operation": "fraud_detection"},
        ) as span:

            result = self.graph.invoke(
                {"transaction": transaction}
            )["result"]

            if span:
                span.update(
                    output={
                        "suspicious": result["suspicious"],
                        "risk_level": result["risk_level"],
                        "risk_score": result["risk_score"],
                        "violated_rule_ids": [
                            rule["rule_id"]
                            for rule in result["violated_rules"]
                        ],
                    }
                )

            return result
