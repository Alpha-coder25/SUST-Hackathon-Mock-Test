"""Tests for the rules-based ticket classifier."""

from app.classifier import classify


class TestPhishingClassification:
    """Messages containing phishing / social engineering indicators."""

    def test_otp_request(self):
        result = classify("Someone called and asked for my OTP")
        assert result["case_type"] == "phishing_or_social_engineering"
        assert result["severity"] == "critical"
        assert result["department"] == "fraud_risk"
        assert result["human_review_required"] is True

    def test_pin_request(self):
        result = classify("They asked for my PIN number")
        assert result["case_type"] == "phishing_or_social_engineering"
        assert result["severity"] == "critical"

    def test_password_request(self):
        result = classify("A caller wanted my password")
        assert result["case_type"] == "phishing_or_social_engineering"
        assert result["severity"] == "critical"

    def test_card_number_request(self):
        result = classify("Someone asked for my card number on the phone")
        assert result["case_type"] == "phishing_or_social_engineering"

    def test_cvv_request(self):
        result = classify("They requested my CVV code")
        assert result["case_type"] == "phishing_or_social_engineering"

    def test_share_your_credentials(self):
        result = classify("Please share your account details with the agent")
        assert result["case_type"] == "phishing_or_social_engineering"

    def test_bkash_agent_called(self):
        result = classify("A bkash agent called asking for my PIN")
        assert result["case_type"] == "phishing_or_social_engineering"

    def test_verify_your_account(self):
        result = classify("They asked me to verify your account immediately")
        assert result["case_type"] == "phishing_or_social_engineering"

    def test_summary_safety(self):
        """Agent summary should never contain sensitive tokens."""
        result = classify("Someone asked for my OTP and password")
        summary = result["agent_summary"].lower()
        assert "otp" not in summary
        assert "pin" not in summary
        assert "password" not in summary
        assert "cvv" not in summary
        assert "card number" not in summary

    def test_confidence_high(self):
        result = classify("Someone called and asked for my OTP PIN and password")
        assert result["confidence"] >= 0.85


class TestWrongTransferClassification:
    """Messages about sending money to the wrong recipient."""

    def test_wrong_number(self):
        result = classify("I sent 3000 to wrong number")
        assert result["case_type"] == "wrong_transfer"
        assert result["severity"] == "high"
        assert result["department"] == "dispute_resolution"
        assert result["human_review_required"] is False

    def test_sent_to_wrong(self):
        result = classify("I sent to wrong recipient by mistake")
        assert result["case_type"] == "wrong_transfer"

    def test_mistakenly_sent(self):
        result = classify("I mistakenly sent money to someone else")
        assert result["case_type"] == "wrong_transfer"

    def test_channel_included(self):
        result = classify("I sent 3000 to wrong number", channel="app")
        assert result["case_type"] == "wrong_transfer"
        assert "app" in result["agent_summary"]

    def test_confidence_high(self):
        result = classify("I sent to wrong number and wrong recipient")
        assert result["confidence"] >= 0.85


class TestPaymentFailedClassification:
    """Messages about failed payments or unexpected deductions."""

    def test_payment_failed(self):
        result = classify("My payment failed but balance deducted")
        assert result["case_type"] == "payment_failed"
        assert result["severity"] == "high"
        assert result["department"] == "payments_ops"

    def test_balance_deducted(self):
        result = classify("My balance deducted but transaction failed")
        assert result["case_type"] == "payment_failed"

    def test_transaction_failed(self):
        result = classify("The transaction failed and money is gone")
        assert result["case_type"] == "payment_failed"

    def test_money_deducted_but(self):
        result = classify("Money deducted but no confirmation received")
        assert result["case_type"] == "payment_failed"


class TestRefundRequestClassification:
    """Messages requesting refunds."""

    def test_basic_refund(self):
        result = classify("I want a refund for my last transaction")
        assert result["case_type"] == "refund_request"
        assert result["severity"] == "low"
        assert result["department"] == "customer_support"

    def test_refund_with_dispute(self):
        """Refund + dispute language: classifier prioritizes wrong_transfer over refund."""
        result = classify("I want a refund for the wrong number I sent to")
        # wrong_transfer takes priority over refund in the classifier
        assert result["case_type"] == "wrong_transfer"
        assert result["severity"] == "high"

    def test_cancel_order(self):
        result = classify("I changed my mind, cancel my order")
        assert result["case_type"] == "refund_request"

    def test_return_my_money(self):
        result = classify("Please return my money")
        assert result["case_type"] == "refund_request"


class TestOtherClassification:
    """Messages that don't match any defined category."""

    def test_general_inquiry(self):
        result = classify("How do I update my profile?")
        assert result["case_type"] == "other"
        assert result["severity"] == "low"
        assert result["department"] == "customer_support"
        assert result["human_review_required"] is False

    def test_greeting(self):
        result = classify("Hello, I need help")
        assert result["case_type"] == "other"

    def test_irrelevant(self):
        result = classify("What time do you close?")
        assert result["case_type"] == "other"

    def test_confidence_low(self):
        result = classify("Just checking something")
        assert result["confidence"] == 0.45


class TestEdgeCases:
    """Edge cases like empty inputs, mixed content, etc."""

    def test_empty_message(self):
        result = classify("")
        assert result["case_type"] == "other"
        assert result["severity"] == "low"
        assert result["confidence"] == 0.40

    def test_whitespace_only(self):
        result = classify("   ")
        assert result["case_type"] == "other"

    def test_none_message(self):
        """classify should handle None gracefully via falsy check."""
        result = classify(None)  # type: ignore
        assert result["case_type"] == "other"

    def test_case_insensitivity(self):
        """Keywords should be matched case-insensitively."""
        result_upper = classify("I sent 3000 to WRONG NUMBER")
        result_mixed = classify("PAYMENT FAILED but balance deducted")
        assert result_upper["case_type"] == "wrong_transfer"
        assert result_mixed["case_type"] == "payment_failed"

    def test_phishing_takes_priority(self):
        """Phishing should win even if other keywords also match."""
        result = classify("Someone asked for my OTP and I sent money to wrong number")
        assert result["case_type"] == "phishing_or_social_engineering"
        assert result["severity"] == "critical"

    def test_wrong_transfer_takes_priority_over_payment_failed(self):
        result = classify("I sent to wrong number and payment failed")
        assert result["case_type"] == "wrong_transfer"

    def test_locale_passthrough(self):
        """Locale should not affect classification logic (for now)."""
        result = classify("I sent to wrong number", locale="bn")
        assert result["case_type"] == "wrong_transfer"


class TestChannelInSummary:
    """Agent summary should include the channel name."""

    def test_app_channel(self):
        result = classify("Payment failed", channel="app")
        assert "app" in result["agent_summary"].lower()

    def test_sms_channel(self):
        result = classify("I want a refund", channel="sms")
        assert "sms" in result["agent_summary"].lower()

    def test_call_center_channel(self):
        result = classify("How do I register?", channel="call_center")
        assert "call_center" in result["agent_summary"].lower()

    def test_unknown_channel(self):
        result = classify("Payment failed")
        assert "unspecified" in result["agent_summary"].lower()


class TestConfidenceScoring:
    """Confidence score calculations."""

    def test_other_confidence(self):
        result = classify("Just a question")
        assert result["confidence"] == 0.45

    def test_single_keyword_confidence(self):
        result = classify("I want a refund")
        # 1 match in 4 words → ratio 0.25 → 0.90
        assert result["confidence"] == 0.90

    def test_multiple_keyword_confidence(self):
        # Multiple keywords: 'refund' + 'cancel my order'
        result = classify("I want a refund, please cancel my order")
        # 2 matches in 8 words → ratio 0.25 → 0.90
        assert result["confidence"] >= 0.90
