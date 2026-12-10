from fastapi.testclient import TestClient
from app.main import app


def test_health():
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "UP"


def test_fraud_endpoint():
    with TestClient(app) as client:
        response = client.post("/transaction/fraud", json={
            "transaction_id": "TEST-API-001", "account_number": "ACCT1001", "amount": "250000",
            "currency": "INR", "transaction_type": "DEBIT", "timestamp": "2026-12-09T10:00:00Z",
            "beneficiary_id": "NEW-BENEFICIARY", "country": "IN", "channel": "ONLINE"
        })
        assert response.status_code == 200
        assert response.json()["suspicious"] is True
        assert len(response.json()["violated_rules"]) > 0
