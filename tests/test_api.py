"""Tests for the FastAPI endpoints (health check, ticket classification)."""

import os
from typing import Generator
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Generator:
    """Provide a TestClient for the FastAPI app."""
    with TestClient(app) as c:
        yield c


# ── Health Check ────────────────────────────────────────────────────────────


class TestHealthEndpoint:
    def test_health_returns_ok(self, client: TestClient):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    def test_health_method_not_allowed(self, client: TestClient):
        resp = client.post("/health")
        assert resp.status_code == 405


# ── Sort Ticket (Rules-based, default mode) ────────────────────────────────


class TestSortTicketRulesBased:
    """These tests run with USE_LLM=false (the default)."""

    def test_wrong_transfer(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-001",
                "message": "I sent 3000 to wrong number",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ticket_id"] == "T-001"
        assert data["case_type"] == "wrong_transfer"
        assert data["severity"] == "high"
        assert data["department"] == "dispute_resolution"
        assert data["human_review_required"] is False
        assert 0 <= data["confidence"] <= 1

    def test_phishing(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-003",
                "message": "Someone asked for my OTP",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["case_type"] == "phishing_or_social_engineering"
        assert data["severity"] == "critical"
        assert data["department"] == "fraud_risk"
        assert data["human_review_required"] is True

    def test_payment_failed(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-002",
                "message": "My payment failed but balance deducted",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["case_type"] == "payment_failed"
        assert data["department"] == "payments_ops"

    def test_refund_request(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-004",
                "message": "I want a refund",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["case_type"] == "refund_request"

    def test_other(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-005",
                "message": "How do I update my profile?",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["case_type"] == "other"
        assert data["severity"] == "low"

    def test_with_all_optional_fields(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-006",
                "channel": "sms",
                "locale": "bn",
                "message": "I sent money to wrong number",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["case_type"] == "wrong_transfer"
        assert "sms" in data["agent_summary"]

    def test_response_schema(self, client: TestClient):
        """Verify all expected response fields are present."""
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-007",
                "message": "Payment failed",
            },
        )
        data = resp.json()
        assert set(data.keys()) == {
            "ticket_id",
            "case_type",
            "severity",
            "department",
            "agent_summary",
            "human_review_required",
            "confidence",
        }


class TestSortTicketValidation:
    """Input validation edge cases."""

    def test_missing_message(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={"ticket_id": "T-001"},
        )
        assert resp.status_code == 422  # Validation error

    def test_missing_ticket_id(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={"message": "Payment failed"},
        )
        assert resp.status_code == 422

    def test_empty_body(self, client: TestClient):
        resp = client.post("/sort-ticket", json={})
        assert resp.status_code == 422

    def test_invalid_channel(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-001",
                "channel": "invalid_channel",
                "message": "Payment failed",
            },
        )
        assert resp.status_code == 422

    def test_invalid_locale(self, client: TestClient):
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-001",
                "locale": "invalid",
                "message": "Payment failed",
            },
        )
        assert resp.status_code == 422


# ── LLM Mode Tests ─────────────────────────────────────────────────────────


class TestSortTicketLLMMode:
    """These tests enable LLM mode via environment variable override."""

    @pytest.fixture(autouse=True)
    def setup_llm(self):
        """Enable LLM mode for all tests in this class."""
        with patch.dict(os.environ, {"USE_LLM": "true", "OPENROUTER_API_KEY": "test-key"}):
            yield

    def test_llm_fallback_to_rules_on_api_failure(self, client: TestClient):
        """When the LLM API call fails (fake key), fallback to rules."""
        resp = client.post(
            "/sort-ticket",
            json={
                "ticket_id": "T-001",
                "message": "I sent 3000 to wrong number",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        # Should fall back to rules-based classification
        assert data["case_type"] == "wrong_transfer"
        assert data["confidence"] > 0

    def test_llm_skipped_when_key_empty(self, client: TestClient):
        """When OPENROUTER_API_KEY is empty, skip LLM entirely."""
        with patch.dict(os.environ, {"USE_LLM": "true", "OPENROUTER_API_KEY": ""}):
            resp = client.post(
                "/sort-ticket",
                json={
                    "ticket_id": "T-002",
                    "message": "Payment failed",
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["case_type"] == "payment_failed"
