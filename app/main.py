"""
QueueStorm — FastAPI ticket classification service.

Endpoints:
  GET  /health       → health check
  POST /sort-ticket  → classify a support ticket

Optional LLM mode via OpenRouter (openai/gpt-oss-120b:free) with
automatic fallback to rules-based classifier on timeout / error.
"""

import json
import os
from typing import Optional, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.classifier import classify

# ── Config ──────────────────────────────────────────────────────────────────
USE_LLM = os.environ.get("USE_LLM", "false").lower() == "true"
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
LLM_MODEL = "openai/gpt-oss-120b:free"
LLM_TIMEOUT_S = 8.0

# ── Schemas ─────────────────────────────────────────────────────────────────

class TicketRequest(BaseModel):
    ticket_id: str
    channel: Optional[Literal["app", "sms", "call_center", "merchant_portal"]] = None
    locale: Optional[Literal["bn", "en", "mixed"]] = None
    message: str


class TicketResponse(BaseModel):
    ticket_id: str
    case_type: Literal[
        "wrong_transfer",
        "payment_failed",
        "refund_request",
        "phishing_or_social_engineering",
        "other",
    ]
    severity: Literal["low", "medium", "high", "critical"]
    department: Literal[
        "customer_support",
        "dispute_resolution",
        "payments_ops",
        "fraud_risk",
    ]
    agent_summary: str
    human_review_required: bool
    confidence: float


# ── App ─────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="QueueStorm",
    description="Ticket classification service for digital finance support",
    version="1.0.0",
)


# ── Optional LLM classifier (OpenRouter) ────────────────────────────────────

LLM_SYSTEM_PROMPT = (
    "You are a ticket classifier for a digital finance support system. "
    "Given a customer message, respond ONLY with a JSON object (no markdown, no preamble) with these fields: "
    "case_type: one of [wrong_transfer, payment_failed, refund_request, phishing_or_social_engineering, other] "
    "severity: one of [low, medium, high, critical] "
    "department: one of [customer_support, dispute_resolution, payments_ops, fraud_risk] "
    "agent_summary: one or two neutral sentences. NEVER ask the customer to share PIN, OTP, password, or full card number in this summary, even descriptively quoting them. "
    "confidence: float between 0 and 1. "
    "Set severity to critical and case_type to phishing_or_social_engineering for any message involving requests for OTP, PIN, password, or card details."
)

BANNED_TOKENS = ["otp", "pin", "password", "cvv", "card number"]


def _classify_with_llm(message: str) -> Optional[dict]:
    """Call OpenRouter LLM; return parsed dict or None on failure."""
    if not OPENROUTER_API_KEY:
        return None

    try:
        import httpx

        resp = httpx.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": LLM_MODEL,
                "messages": [
                    {"role": "system", "content": LLM_SYSTEM_PROMPT},
                    {"role": "user", "content": message},
                ],
                "temperature": 0,
            },
            timeout=LLM_TIMEOUT_S,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        result = json.loads(content)

        # Validate required fields
        required = {"case_type", "severity", "department", "agent_summary", "confidence"}
        if not required.issubset(result.keys()):
            return None

        # Safety check: discard summary if it contains banned tokens
        summary = result.get("agent_summary", "")
        if any(tok in summary.lower() for tok in BANNED_TOKENS):
            result["agent_summary"] = (
                "Customer reports an issue involving sensitive account "
                "verification details."
            )

        return result
    except Exception:
        return None


# ── Endpoints ───────────────────────────────────────────────────────────────


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/sort-ticket", response_model=TicketResponse)
def sort_ticket(req: TicketRequest):
    try:
        # Try LLM first if enabled
        if USE_LLM:
            result = _classify_with_llm(req.message)
        else:
            result = None

        # Fallback to rules-based classifier
        if result is None:
            result = classify(req.message, req.channel, req.locale)

        # Compute human_review_required
        human_review = (
            result.get("severity") == "critical"
            or result.get("case_type") == "phishing_or_social_engineering"
        )

        return TicketResponse(
            ticket_id=req.ticket_id,
            case_type=result["case_type"],
            severity=result["severity"],
            department=result["department"],
            agent_summary=result["agent_summary"],
            human_review_required=human_review,
            confidence=result["confidence"],
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
