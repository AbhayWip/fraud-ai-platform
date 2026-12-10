from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, Field, ConfigDict


class TransactionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: str = Field(min_length=1, max_length=64)
    account_number: str = Field(min_length=3, max_length=32)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    transaction_type: Literal["DEBIT", "CREDIT"] = "DEBIT"
    timestamp: datetime
    beneficiary_id: str | None = Field(default=None, max_length=64)
    country: str = Field(default="IN", min_length=2, max_length=2)
    channel: str = Field(default="ONLINE", max_length=24)
    remarks: str | None = Field(default=None, max_length=256)


class RuleViolation(BaseModel):
    rule_id: str
    rule_name: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    evidence: str


class FraudDetectionResponse(BaseModel):
    transaction_id: str
    suspicious: bool
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    risk_score: int = Field(ge=0, le=100)
    violated_rules: list[RuleViolation]
    investigation_summary: str
    recommended_action: str
    correlation_id: str


class ExplainRequest(BaseModel):
    transaction_id: str
    account_number: str
    amount: Decimal
    currency: str = "INR"
    violated_rules: list[RuleViolation]
    correlation_id: str | None = None


class ExplanationResponse(BaseModel):
    transaction_id: str
    explanation: str
    rule_explanations: list[dict[str, Any]]
    investigation_checklist: list[str]
    privacy: dict[str, Any]
    correlation_id: str
