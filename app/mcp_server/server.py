import json
from mcp.server.fastmcp import FastMCP
from app.config import get_settings
from app.services.rag import RuleKnowledgeBase

mcp = FastMCP("fraud-rule-explanation-server", stateless_http=True)
_kb = RuleKnowledgeBase(get_settings().rules_path)


@mcp.tool()
def get_rule_explanation(rule_id: str) -> dict:
    """Return the approved explanation and investigation guidance for a fraud rule ID."""
    rule = _kb.get_by_id(rule_id)
    if not rule:
        return {"rule_id": rule_id, "name": "Unknown rule", "description": "No rule exists with this ID.",
                "investigation_guidance": "Escalate to fraud operations and verify the rule catalogue."}
    # Return only rule catalogue fields; no customer/account data is accepted by this tool.
    return {k: rule[k] for k in ("rule_id", "name", "description", "severity", "investigation_guidance")}


if __name__ == "__main__":
    mcp.settings.host = "0.0.0.0"
    mcp.settings.port = 8001
    mcp.run(transport="streamable-http")
