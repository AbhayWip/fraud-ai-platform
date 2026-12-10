
import re
from typing import TypedDict

from langgraph.graph import StateGraph, END

from app.schemas import ExplainRequest
from app.services.rag import RuleKnowledgeBase
from app.services.mcp_client import MCPRuleClient
from app.services.telemetry import observe


SENSITIVE_PATTERNS = [
    re.compile(r"\b\d{8,18}\b"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"\b(?:\+?\d[\d\s-]{8,}\d)\b"),
]


def sanitize_for_mcp(text: str) -> str:
    for pattern in SENSITIVE_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


class ExplainState(TypedDict, total=False):
    request: ExplainRequest
    sanitized_evidence: list[dict]
    rule_explanations: list[dict]
    response: dict


class SuspiciousTransactionExplainer:

    def __init__(
        self,
        kb: RuleKnowledgeBase,
        mcp_client: MCPRuleClient,
    ):
        self.kb = kb
        self.mcp_client = mcp_client

        graph = StateGraph(ExplainState)

        graph.add_node("privacy_filter", self.privacy_filter)
        graph.add_node("retrieve_explanations", self.retrieve_explanations)
        graph.add_node("compose_response", self.compose_response)

        graph.set_entry_point("privacy_filter")
        graph.add_edge("privacy_filter", "retrieve_explanations")
        graph.add_edge("retrieve_explanations", "compose_response")
        graph.add_edge("compose_response", END)

        self.graph = graph.compile()

    def privacy_filter(self, state: ExplainState):

        # Evidence stays inside this application.
        # MCP receives only rule_id.
        safe = [
            {
                "rule_id": item.rule_id,
                "evidence": sanitize_for_mcp(item.evidence),
            }
            for item in state["request"].violated_rules
        ]

        return {"sanitized_evidence": safe}

    async def retrieve_explanations(self, state: ExplainState):

        explanations = []

        for item in state["sanitized_evidence"]:

            rule_id = item["rule_id"]

            try:
                with observe(
                    "mcp-get-rule-explanation",
                    {"rule_id": rule_id},
                ) as span:

                    # Only rule_id crosses the MCP boundary.
                    details = await self.mcp_client.get_rule_explanation(
                        rule_id
                    )

                    if span:
                        span.update(
                            output={
                                "rule_id": rule_id,
                                "lookup_status": "success",
                            }
                        )

            except Exception as exc:

                # MCP failure is recorded, then local KB fallback is used.
                with observe(
                    "mcp-local-fallback",
                    {
                        "rule_id": rule_id,
                        "error_type": type(exc).__name__,
                    },
                ) as span:

                    details = (
                        self.kb.get_by_id(rule_id)
                        or {
                            "rule_id": rule_id,
                            "name": "Unknown rule",
                            "investigation_guidance":
                                "Escalate to fraud operations.",
                        }
                    )

                    if span:
                        span.update(
                            output={"fallback_used": True}
                        )

            explanations.append(
                {
                    "rule_id": rule_id,
                    "evidence": item["evidence"],
                    "details": details,
                }
            )

        return {"rule_explanations": explanations}

    def compose_response(self, state: ExplainState):

        items = state["rule_explanations"]

        descriptions = [
            (
                f"{item['rule_id']} "
                f"({item['details'].get('name', 'rule')}): "
                f"{item['details'].get('description', '')} "
                f"Evidence: {item['evidence']} "
                f"Next step: "
                f"{item['details'].get('investigation_guidance', '')}"
            )
            for item in items
        ]

        return {
            "response": {
                "explanation": (
                    " ".join(descriptions)
                    or "No rule violations were supplied."
                ),
                "rule_explanations": items,
                "investigation_checklist": [
                    "Confirm the customer initiated the transaction.",
                    "Review device, session, and authentication signals.",
                    "Validate beneficiary details and recent account activity.",
                    "Record analyst rationale and follow institution escalation policy.",
                ],
                "privacy": {
                    "mcp_payload_minimized": True,
                    "account_number_shared_with_mcp": False,
                    "customer_name_shared_with_mcp": False,
                    "note": (
                        "Only rule IDs are sent to MCP; "
                        "transaction evidence stays within this service."
                    ),
                },
            }
        }

    async def run(self, request: ExplainRequest):

        with observe(
            "suspicious-transaction-explainer",
            {"operation": "fraud_explanation"},
        ) as span:

            result = (
                await self.graph.ainvoke({"request": request})
            )["response"]

            if span:
                span.update(
                    output={
                        "explained_rule_ids": [
                            item["rule_id"]
                            for item in result["rule_explanations"]
                        ],
                        "explanation_status": "success",
                    }
                )

            return result
