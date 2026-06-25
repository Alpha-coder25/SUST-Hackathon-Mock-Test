"""
QueueStorm — FastAPI ticket classification service.

Endpoints:
  GET  /health       → health check
  POST /sort-ticket  → classify a support ticket

Optional LLM mode via OpenRouter (openai/gpt-oss-120b:free) with
automatic fallback to rules-based classifier on timeout / error.
"""

import json
import logging
import os
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.classifier import classify

# ── Logging ─────────────────────────────────────────────────────────────────

logger = logging.getLogger("queuestorm")

# Ensure we have a console handler if not already configured
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter(
            "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    logger.addHandler(_handler)


# ── Config ──────────────────────────────────────────────────────────────────
USE_LLM = os.environ.get("USE_LLM", "false").lower() == "true"
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
LLM_MODEL = "openai/gpt-oss-120b:free"
LLM_TIMEOUT_S = 8.0

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))

# ── Schemas ─────────────────────────────────────────────────────────────────

class TicketRequest(BaseModel):
    ticket_id: str = Field(..., min_length=1, description="Unique ticket identifier")
    channel: Optional[Literal["app", "sms", "call_center", "merchant_portal"]] = None
    locale: Optional[Literal["bn", "en", "mixed"]] = None
    message: str = Field(..., min_length=1, max_length=5000, description="Customer message")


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
    version="1.1.0",
)


@app.on_event("startup")
async def on_startup():
    """Log startup configuration."""
    logger.info(
        "QueueStorm v1.1.0 starting — LLM_mode=%s, model=%s",
        USE_LLM,
        LLM_MODEL if USE_LLM else "disabled",
    )


@app.on_event("shutdown")
async def on_shutdown():
    logger.info("QueueStorm shutting down")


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
        logger.warning("LLM mode enabled but OPENROUTER_API_KEY not set — skipping LLM")
        return None

    try:
        import httpx

        logger.debug("Calling LLM model=%s with message length=%d", LLM_MODEL, len(message))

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
            logger.warning("LLM response missing required fields: %s", required - result.keys())
            return None

        # Safety check: discard summary if it contains banned tokens
        summary = result.get("agent_summary", "")
        if any(tok in summary.lower() for tok in BANNED_TOKENS):
            logger.warning("LLM summary contained banned tokens — redacting")
            result["agent_summary"] = (
                "Customer reports an issue involving sensitive account "
                "verification details."
            )

        logger.info("LLM classification succeeded: %s / %s", result["case_type"], result["severity"])
        return result
    except httpx.TimeoutException:
        logger.warning("LLM request timed out after %ss — falling back to rules", LLM_TIMEOUT_S)
        return None
    except httpx.HTTPStatusError as e:
        logger.warning("LLM API returned %s — falling back to rules", e.response.status_code)
        return None
    except json.JSONDecodeError:
        logger.warning("LLM response was not valid JSON — falling back to rules")
        return None
    except Exception as e:
        logger.warning("LLM classification failed: %s — falling back to rules", str(e))
        return None


# ── Endpoints ───────────────────────────────────────────────────────────────


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/sort-ticket", response_model=TicketResponse)
def sort_ticket(req: TicketRequest):
    logger.info(
        "Classifying ticket=%s channel=%s locale=%s message_len=%d",
        req.ticket_id,
        req.channel or "-",
        req.locale or "-",
        len(req.message),
    )

    try:
        # Try LLM first if enabled
        if USE_LLM:
            result = _classify_with_llm(req.message)
        else:
            result = None

        # Fallback to rules-based classifier
        if result is None:
            result = classify(req.message, req.channel, req.locale)
            logger.debug("Rules-based classification used for ticket=%s", req.ticket_id)
        else:
            logger.debug("LLM classification used for ticket=%s", req.ticket_id)

        # Compute human_review_required
        human_review = (
            result.get("severity") == "critical"
            or result.get("case_type") == "phishing_or_social_engineering"
        )

        response = TicketResponse(
            ticket_id=req.ticket_id,
            case_type=result["case_type"],
            severity=result["severity"],
            department=result["department"],
            agent_summary=result["agent_summary"],
            human_review_required=human_review,
            confidence=result["confidence"],
        )

        logger.info(
            "Classified ticket=%s → %s / %s (dept=%s, review=%s, conf=%.2f)",
            req.ticket_id,
            response.case_type,
            response.severity,
            response.department,
            response.human_review_required,
            response.confidence,
        )

        return response
    except ValueError as e:
        logger.error("Validation error for ticket=%s: %s", req.ticket_id, str(e))
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("Unexpected error classifying ticket=%s", req.ticket_id)
        raise HTTPException(status_code=500, detail="Internal classification error")
