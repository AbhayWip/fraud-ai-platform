# Transaction Fraud Detection & Anomaly Explanation Service

A runnable Agentic AI reference project implementing the supplied assignment screenshots and the six fraud rules in the follow-up screenshots.

## Architecture and responsibilities

1. **FastAPI REST layer** exposes the two required POST endpoints.
2. **Coordinator Agent** routes by endpoint/operation using deterministic code; it does not call an LLM.
3. **Suspicious Transaction Finder Agent (LangGraph)** loads account and transaction history from SQLite, executes deterministic rules, retrieves supporting rule documents using local TF-IDF RAG, and returns a risk assessment and concise evidence summary.
4. **Suspicious Transaction Explanatory Agent (LangGraph)** minimizes data before the MCP boundary, requests rule details from MCP, and composes an analyst-oriented explanation and checklist.
5. **MCP server** exposes `get_rule_explanation(rule_id)`. It accepts only a rule ID and returns approved rule-catalogue content; it never receives an account number, customer name, balance or full transaction payload.
6. **Observability** supports LangSmith tracing through environment configuration.
7. **Evaluation** includes deterministic finder checks and explanation/privacy checks; pytest covers API and selected rules.

```text
Financial Institution
        |
     FastAPI
        |
 Coordinator (deterministic router)
       / \\
      /   \\
 Finder   Explainer
 LangGraph LangGraph
   |          |
 SQLite      PII/data minimization
   |          |
 Rule Engine  MCP Client ------> MCP Server
   |                              |
 TF-IDF RAG <---------------- Rule Catalogue
   |
 Risk assessment + evidence

LangSmith tracing | Evaluation | Docker
```

## Exact assignment rules implemented

| Rule ID | Rule | Demo detection logic |
|---|---|---|
| FR-001 | High-value transaction | Amount > INR 100,000 |
| FR-002 | Large cash deposit | CREDIT cash transaction > INR 50,000 |
| FR-003 | Large cash withdrawal | DEBIT cash transaction > INR 50,000 |
| FR-004 | Multiple transactions below threshold | At least 3 cash transactions between 80% and 100% of INR 100,000 in the previous 24 hours |
| FR-005 | Sudden increase in transaction value | Amount > 5 times the historical average amount |
| FR-006 | Unusual transaction frequency | More than 5 prior transactions in the previous 10 minutes |

**Thresholds are demonstration defaults, not regulatory limits.** Configure them to match the financial institution's approved policy before any real use. Cash is identified in this demo by `channel="CASH"` or the word `cash` in remarks. FR-004 counts persisted cash transactions whose channel is `CASH` or whose remarks contain `cash`. FR-006 includes the current transaction in its velocity count.

## REST APIs

### `POST /transaction/fraud`

Request:

```json
{
  "transaction_id": "TXN-9001",
  "account_number": "ACCT1001",
  "amount": "250000",
  "currency": "INR",
  "transaction_type": "DEBIT",
  "timestamp": "2026-12-09T10:00:00Z",
  "beneficiary_id": "NEW-BENEFICIARY",
  "country": "IN",
  "channel": "ONLINE",
  "remarks": "urgent transfer"
}
```

Returns `suspicious`, `risk_level`, `risk_score`, `violated_rules`, `investigation_summary`, `recommended_action` and `correlation_id`.

### `POST /transaction/fraud/explain`

Pass the transaction ID, account number, amount and `violated_rules` from the detection response. The explainer sends only the rule ID to MCP. Evidence and all account/customer fields stay within the application boundary.

## Local setup

Requires Python 3.11+.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
```

Start MCP in terminal 1:

```bash
python -m app.mcp_server.server
```

Start API in terminal 2:

```bash
uvicorn app.main:app --reload --port 8000
```

Swagger UI: `http://localhost:8000/docs`.

## Docker

```bash
docker compose up --build
```

API: `http://localhost:8000`; MCP: `http://localhost:8001/mcp`.

## Tests and evaluation

```bash
pytest -q
python -m app.evaluation
```

LangSmith can be enabled using `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` in `.env`. This reference project deliberately uses deterministic rule logic and TF-IDF retrieval; it does not require an LLM key to run. An LLM can be added for natural-language explanation, but must not be allowed to invent or alter the rule decision.

## Security and production caveats

This is a learning/reference implementation, not a production fraud decision engine. Use synthetic data only. Before production, add authentication/authorization, PostgreSQL and migrations, idempotency, immutable audit events, encryption, secret management, network segmentation, DLP, rate limiting, institution-approved thresholds, rule/model versioning, human review, calibrated evaluation, drift monitoring and load/security testing. A rule trigger is a suspiciousness signal, not proof of fraud.
