
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.config import get_settings
from app.database import init_db, save_transaction
from app.schemas import (
    TransactionRequest,
    FraudDetectionResponse,
    ExplainRequest,
    ExplanationResponse,
)
from app.services.rag import RuleKnowledgeBase
from app.services.mcp_client import MCPRuleClient
from app.services.telemetry import (
    observe,
    flush_langfuse,
    shutdown_langfuse,
)
from app.agents.finder import SuspiciousTransactionFinder
from app.agents.explainer import SuspiciousTransactionExplainer
from app.coordinator import CoordinatorAgent


settings = get_settings()

kb = RuleKnowledgeBase(settings.rules_path)
finder = SuspiciousTransactionFinder(kb)

explainer = SuspiciousTransactionExplainer(
    kb,
    MCPRuleClient(),
)

coordinator = CoordinatorAgent(finder, explainer)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()

    try:
        yield
    finally:
        flush_langfuse()
        shutdown_langfuse()


app = FastAPI(
    title="Transaction Fraud Detection & Anomaly Explanation Service",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    return {
        "status": "UP",
        "service": "transaction-fraud-ai",
    }


@app.post(
    "/transaction/fraud",
    response_model=FraudDetectionResponse,
)
def detect_fraud(tx: TransactionRequest):

    correlation_id = str(uuid.uuid4())

    try:
        with observe(
            "api-transaction-fraud",
            {
                "operation": "detect_fraud",
                "correlation_id": correlation_id,
            },
        ) as span:

            result = coordinator.route("detect").run(tx)
            save_transaction(tx)

            response = {
                "transaction_id": tx.transaction_id,
                **result,
                "correlation_id": correlation_id,
            }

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
                        "status": "success",
                    }
                )

            return response

    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


@app.post(
    "/transaction/fraud/explain",
    response_model=ExplanationResponse,
)
async def explain_fraud(request: ExplainRequest):

    correlation_id = (
        request.correlation_id or str(uuid.uuid4())
    )

    with observe(
        "api-transaction-fraud-explain",
        {
            "operation": "explain_fraud",
            "correlation_id": correlation_id,
            "violated_rule_ids": [
                item.rule_id
                for item in request.violated_rules
            ],
        },
    ) as span:

        result = await coordinator.route("explain").run(request)

        response = {
            "transaction_id": request.transaction_id,
            **result,
            "correlation_id": correlation_id,
        }

        if span:
            span.update(
                output={
                    "explained_rule_ids": [
                        item["rule_id"]
                        for item in result["rule_explanations"]
                    ],
                    "status": "success",
                }
            )

        return response
