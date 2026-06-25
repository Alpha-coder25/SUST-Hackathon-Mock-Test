"""
QueueStorm — Rules-based ticket classifier for digital finance support.

Deterministic keyword + heuristic classification.
No external dependencies beyond the standard library.
"""

import os
from typing import Optional

# ── Banned tokens for agent_summary safety check ──
BANNED_SUMMARY_TOKENS = ["otp", "pin", "password", "cvv", "card number", "share your"]


def _contains_any(text: str, keywords: list[str]) -> bool:
    """Case-insensitive check if any keyword appears in text."""
    lower = text.lower()
    return any(kw in lower for kw in keywords)


def _build_summary(case_type: str, channel: Optional[str], message: str) -> str:
    """Build a neutral 1-2 sentence summary from the matched case type.

    Safety rule: never echo sensitive tokens like OTP/PIN/password back
    as an instruction.  Use 'sensitive credentials' or similar instead.
    """

    channel_str = channel or "unspecified channel"

    summaries = {
        "phishing_or_social_engineering": (
            "Customer reports being contacted by someone requesting sensitive "
            "account verification details; potential phishing attempt."
        ),
        "wrong_transfer": (
            f"Customer reports sending funds to the wrong recipient via {channel_str}."
        ),
        "payment_failed": (
            f"Customer reports a payment failure or unexpected deduction via {channel_str}."
        ),
        "refund_request": (
            f"Customer is requesting a refund for a transaction made via {channel_str}."
        ),
        "other": (
            f"Customer inquiry via {channel_str} that does not match a defined case type."
        ),
    }

    summary = summaries.get(case_type, summaries["other"])

    # Post-check: if any banned token slipped through, replace it
    if _contains_any(summary, BANNED_SUMMARY_TOKENS):
        summary = (
            f"Customer reports an issue involving sensitive account "
            f"verification details via {channel_str}."
        )

    return summary


def _calc_confidence(case_type: str, matched_keywords: list[str], message: str) -> float:
    """Heuristic confidence scoring.

    - Exact keyword match on primary category tokens → 0.85-0.95
    - Partial / fuzzy match → 0.6-0.75
    - Fallback 'other' → 0.4-0.5
    """
    if case_type == "other":
        return 0.45

    if not matched_keywords:
        return 0.60

    # Higher confidence if multiple keywords matched
    ratio = len(matched_keywords) / max(len(message.split()), 1)
    if ratio > 0.3:
        return 0.95
    elif ratio > 0.15:
        return 0.90
    else:
        return 0.85


def classify(message: str, channel: Optional[str] = None, locale: Optional[str] = None) -> dict:
    """Classify a support ticket message.

    Priority order:
      1. Phishing / social engineering (critical)
      2. Wrong transfer (high)
      3. Payment failed (high)
      4. Refund request (low / high if dispute-related)
      5. Other (low)
    """

    if not message or not message.strip():
        return {
            "case_type": "other",
            "severity": "low",
            "department": "customer_support",
            "agent_summary": _build_summary("other", channel, message),
            "human_review_required": False,
            "confidence": 0.40,
        }

    msg_lower = message.lower()
    matched_keywords: list[str] = []

    # ── Step 1: Phishing / social engineering (highest priority) ──
    phishing_kw = ["otp", "pin", "password", "card number", "cvv", "share your", "bkash agent called", "verify your account"]
    if _contains_any(msg_lower, phishing_kw):
        matched = [kw for kw in phishing_kw if kw in msg_lower]
        return {
            "case_type": "phishing_or_social_engineering",
            "severity": "critical",
            "department": "fraud_risk",
            "agent_summary": _build_summary("phishing_or_social_engineering", channel, message),
            "human_review_required": True,
            "confidence": _calc_confidence("phishing_or_social_engineering", matched, message),
        }

    # ── Step 2: Wrong transfer ──
    wrong_transfer_kw = ["wrong number", "sent to wrong", "wrong recipient", "mistakenly sent"]
    if _contains_any(msg_lower, wrong_transfer_kw):
        matched = [kw for kw in wrong_transfer_kw if kw in msg_lower]
        return {
            "case_type": "wrong_transfer",
            "severity": "high",
            "department": "dispute_resolution",
            "agent_summary": _build_summary("wrong_transfer", channel, message),
            "human_review_required": False,
            "confidence": _calc_confidence("wrong_transfer", matched, message),
        }

    # ── Step 3: Payment failed ──
    payment_failed_kw = ["payment failed", "balance deducted", "transaction failed", "money deducted but"]
    if _contains_any(msg_lower, payment_failed_kw):
        matched = [kw for kw in payment_failed_kw if kw in msg_lower]
        return {
            "case_type": "payment_failed",
            "severity": "high",
            "department": "payments_ops",
            "agent_summary": _build_summary("payment_failed", channel, message),
            "human_review_required": False,
            "confidence": _calc_confidence("payment_failed", matched, message),
        }

    # ── Step 4: Refund request ──
    refund_kw = ["refund", "changed my mind", "cancel my order", "return my money"]
    if _contains_any(msg_lower, refund_kw):
        matched = [kw for kw in refund_kw if kw in msg_lower]
        # If the refund request also mentions wrong transfer / dispute language
        dispute_kw = ["wrong number", "sent to wrong", "wrong recipient", "mistakenly sent", "dispute"]
        if _contains_any(msg_lower, dispute_kw):
            return {
                "case_type": "refund_request",
                "severity": "high",
                "department": "dispute_resolution",
                "agent_summary": _build_summary("refund_request", channel, message),
                "human_review_required": False,
                "confidence": _calc_confidence("refund_request", matched, message),
            }
        else:
            return {
                "case_type": "refund_request",
                "severity": "low",
                "department": "customer_support",
                "agent_summary": _build_summary("refund_request", channel, message),
                "human_review_required": False,
                "confidence": _calc_confidence("refund_request", matched, message),
            }

    # ── Step 5: Fallback ──
    return {
        "case_type": "other",
        "severity": "low",
        "department": "customer_support",
        "agent_summary": _build_summary("other", channel, message),
        "human_review_required": False,
        "confidence": 0.45,
    }
