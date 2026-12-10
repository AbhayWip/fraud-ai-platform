
from app.schemas import ExplainRequest, RuleViolation
from app.agents.explainer import SuspiciousTransactionExplainer
from app.services.rag import RuleKnowledgeBase


class MockMCPClient:
    """Captures exactly what the application sends to MCP."""

    def __init__(self):
        self.received_arguments = []

    async def get_rule_explanation(self, rule_id: str):
        self.received_arguments.append({"rule_id": rule_id})

        return {
            "rule_id": rule_id,
            "name": "Unusual transaction frequency",
            "description": "Multiple transactions occurred within a short period.",
            "severity": "MEDIUM",
            "investigation_guidance": "Review recent transaction activity."
        }


async def test_sensitive_data_never_reaches_mcp():
    kb = RuleKnowledgeBase("knowledge_base/rules.json")
    mock_mcp = MockMCPClient()

    agent = SuspiciousTransactionExplainer(kb, mock_mcp)

    request = ExplainRequest(
        transaction_id="PRIVACY-TEST-001",
        account_number="123456789012",
        amount=999999,
        violated_rules=[
            RuleViolation(
                rule_id="FR-006",
                rule_name="Unusual transaction frequency",
                severity="MEDIUM",
                evidence=(
                    "Account 123456789012, customer "
                    "Test Customer, amount 999999, "
                    "phone 9876543210"
                )
            )
        ]
    )

    await agent.run(request)

    # Exactly one MCP invocation is expected.
    assert len(mock_mcp.received_arguments) == 1

    # The MCP argument must contain only the rule ID.
    assert mock_mcp.received_arguments[0] == {
        "rule_id": "FR-006"
    }

    # Explicitly verify sensitive values are absent.
    received_text = str(mock_mcp.received_arguments)

    assert "123456789012" not in received_text
    assert "999999" not in received_text
    assert "Test Customer" not in received_text
    assert "9876543210" not in received_text
