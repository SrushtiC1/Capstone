from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock

from app.services.ai_extractor import AIExtractorService, GeminiExtractionSchema
from app.services.business_rules import validate_notice_period


UPDATE_3_TRANSCRIPT = """17:00 – Imran:
"Can you make it 2 kg instead?"

17:20 – Neha:
"1 kg choco truffle tomorrow pls, delivery JP Nagar"

17:45 – Rohit:
"Paid full amount"
"""


def test_gemini_sdk_structured_extraction_and_fallback(monkeypatch):
    # Without API key, active provider must never falsely claim gemini is live
    service = AIExtractorService()
    monkeypatch.setattr(service.settings, "gemini_api_key", "")
    AIExtractorService._last_verified_gemini = False
    status = service.get_runtime_status()
    assert status["active_provider"] == "rule_fallback"
    assert status["gemini_verified"] is False

    # Mock a real google-genai response to verify Pydantic schema validation & Gemini path
    fake_payload = GeminiExtractionSchema(
        intent="create_order",
        items=[{"product": "Chocolate Truffle Cake", "quantity": 1.0, "unit": "kg", "eggless": False, "action": "add"}],
        delivery_date="2026-12-17",
        delivery_time=None,
        fulfillment_type="delivery",
        address="JP Nagar",
        confidence=0.96,
        requires_confirmation=True,
        missing_fields=["delivery_time"],
        explanation="Extracted via Gemini SDK.",
    )
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = MagicMock(text=fake_payload.model_dump_json())

    monkeypatch.setattr(service.settings, "ai_provider", "gemini")
    monkeypatch.setattr(service.settings, "gemini_api_key", "dummy-test-key-not-logged")
    service._gemini_client = fake_client

    extracted = service.extract("Neha", "1 kg choco truffle tomorrow pls, delivery JP Nagar", datetime(2026, 12, 16, 17, 20))
    assert extracted.provider == "gemini"
    assert extracted.intent == "create_order"
    assert extracted.address == "JP Nagar"

    # Now simulate Gemini failure -> must transparently fall back to DeterministicRuleExtractor
    fake_client.models.generate_content.side_effect = RuntimeError("API error")
    fallback_res = service.extract("Neha", "1 kg choco truffle tomorrow pls, delivery JP Nagar", datetime(2026, 12, 16, 17, 20))
    assert fallback_res.provider == "rule_fallback"
    assert fallback_res.intent == "create_order"
    assert fallback_res.address == "JP Nagar"

    # Reset class flag cleanly
    AIExtractorService._last_verified_gemini = False


def test_api_key_never_exposed_in_responses(client):
    for ep in ("/api/health", "/api/settings", "/api/dashboard"):
        resp = client.get(ep)
        assert resp.status_code == 200
        body = resp.text
        assert "AIza" not in body
        assert "sk-" not in body


def test_exact_24_hour_ist_notice_validation():
    msg_ts = datetime(2026, 12, 16, 17, 20)

    # Exactly 24 hours: Valid
    exact_24 = validate_notice_period(msg_ts, datetime(2026, 12, 17).date(), "17:20")
    assert exact_24.is_rejected is False
    assert exact_24.needs_time_confirmation is False
    assert exact_24.status == "passed"

    # Less than 24 hours (23h 59m): Invalid
    under_24 = validate_notice_period(msg_ts, datetime(2026, 12, 17).date(), "17:19")
    assert under_24.is_rejected is True
    assert under_24.status == "failed_notice_period"

    # Missing fulfillment time on next day: Pending Confirmation (never auto-rejected)
    missing_time = validate_notice_period(msg_ts, datetime(2026, 12, 17).date(), None)
    assert missing_time.is_rejected is False
    assert missing_time.needs_time_confirmation is True
    assert missing_time.status == "needs_time_confirmation"


def test_update3_full_pipeline_runs_1_2_3_4_and_all_four_outputs(client):
    # RUN 1 already seeded; verify RUN 2 (re-import original 12 messages) creates 0 duplicates
    from tests.test_daily_operations import CHALLENGE_TRANSCRIPT

    r2 = client.post(
        "/api/operations/run",
        json={"raw_text": CHALLENGE_TRANSCRIPT, "default_date": "2026-12-16", "source_label": "Run 2"},
    ).json()
    assert r2["duplicate_messages_skipped"] == 12
    assert r2["orders_created"] == 0
    assert r2["payments_recorded"] == 0

    # RUN 3: Import Update 3 messages (17:00 Imran, 17:20 Neha, 17:45 Rohit)
    r3_resp = client.post(
        "/api/operations/run",
        json={
            "raw_text": UPDATE_3_TRANSCRIPT,
            "default_date": "2026-12-16",
            "source_label": "Update 3",
        },
    )
    assert r3_resp.status_code == 200
    r3 = r3_resp.json()
    assert r3["total_messages_received"] == 3
    assert r3["newly_processed_messages"] == 3
    assert r3["duplicate_messages_skipped"] == 0
    assert r3["orders_created"] == 1
    assert r3["orders_updated"] == 1
    assert r3["payments_recorded"] == 1

    # OUTPUT 1: Verify Order Table
    orders = client.get("/api/orders").json()
    by_cust = {}
    for o in orders:
        by_cust.setdefault(o["customer_name"], []).append(o)

    assert len(by_cust["Anjali"]) == 1 and by_cust["Anjali"][0]["status"] == "Cancelled"
    assert len(by_cust["Kiran"]) == 1 and by_cust["Kiran"][0]["status"] == "Rejected"
    assert len(by_cust["Divya"]) == 1 and Decimal(str(by_cust["Divya"][0]["final_amount"])) == Decimal("1520.00")
    assert "Farhan" not in by_cust
    assert "Sneha" not in by_cust

    # Imran: modified existing order (1 order only, 2 kg Red Velvet, ₹1,900, original timestamp preserved)
    assert len(by_cust["Imran"]) == 1
    imran = by_cust["Imran"][0]
    assert imran["status"] == "Pending Confirmation"
    assert imran["needs_time_confirmation"] is True
    assert imran["order_date"].startswith("2026-12-16T11:45")
    assert Decimal(str(imran["total_cake_kg"])) == Decimal("2.00")
    assert Decimal(str(imran["final_amount"])) == Decimal("1900.00")
    assert Decimal(str(imran["outstanding_amount"])) == Decimal("1900.00")
    assert any("1.5" in ev["description"] and "2" in ev["description"] for ev in imran["events"])

    # Neha: 1 new order only, 1 kg Choc Truffle, JP Nagar delivery, ₹880, Pending Confirmation
    assert len(by_cust["Neha"]) == 1
    neha = by_cust["Neha"][0]
    assert neha["status"] == "Pending Confirmation"
    assert neha["needs_time_confirmation"] is True
    assert neha["delivery_address"] == "JP Nagar"
    assert Decimal(str(neha["item_subtotal"])) == Decimal("800.00")
    assert Decimal(str(neha["delivery_fee"])) == Decimal("80.00")
    assert Decimal(str(neha["final_amount"])) == Decimal("880.00")
    assert Decimal(str(neha["outstanding_amount"])) == Decimal("880.00")

    # Rohit: paid full ₹1,145 once with Unknown / Not specified method
    assert len(by_cust["Rohit"]) == 1
    rohit = by_cust["Rohit"][0]
    assert Decimal(str(rohit["final_amount"])) == Decimal("1145.00")
    assert Decimal(str(rohit["paid_amount"])) == Decimal("1145.00")
    assert Decimal(str(rohit["outstanding_amount"])) == Decimal("0.00")
    assert len(rohit["payments"]) == 1
    assert rohit["payments"][0]["payment_method"] == "Unknown / Not specified"

    # Kavya: ₹2,088 bill, ₹1,000 paid, ₹1,088 due, Pending Confirmation
    assert len(by_cust["Kavya"]) == 1
    kavya = by_cust["Kavya"][0]
    assert kavya["status"] == "Pending Confirmation"
    assert kavya["needs_time_confirmation"] is True
    assert Decimal(str(kavya["final_amount"])) == Decimal("2088.00")
    assert Decimal(str(kavya["paid_amount"])) == Decimal("1000.00")
    assert Decimal(str(kavya["outstanding_amount"])) == Decimal("1088.00")

    # OUTPUT 2: Billing Summary
    billing = client.get("/api/billing/summary").json()
    assert Decimal(str(billing["total_active_order_value"])) == Decimal("7533.00")
    assert Decimal(str(billing["confirmed_revenue"])) == Decimal("2665.00")  # Rohit 1145 + Divya 1520
    assert Decimal(str(billing["provisional_order_value"])) == Decimal("4868.00")  # Kavya 2088 + Imran 1900 + Neha 880
    assert Decimal(str(billing["total_advance_received"])) == Decimal("2145.00")
    assert Decimal(str(billing["total_outstanding"])) == Decimal("5388.00")

    # OUTPUT 3: Baking Plan
    plan_resp = client.get("/api/baking-plan?target_date=2026-12-16&days=4").json()
    plans = {p["date"]: p for p in plan_resp}

    thu = plans["2026-12-17"]
    assert Decimal(str(thu["confirmed_cake_kg"])) == Decimal("0.00")
    assert Decimal(str(thu["provisional_cake_kg"])) == Decimal("5.00")
    assert Decimal(str(thu["total_cake_kg"])) == Decimal("5.00")
    assert Decimal(str(thu["excess_cake_kg"])) == Decimal("1.00")
    assert thu["utilization_pct"] == 125.0
    assert thu["over_capacity"] is True
    assert thu["brownies_count"] == 12

    fri = plans["2026-12-18"]
    assert Decimal(str(fri["total_cake_kg"])) == Decimal("0.50")
    assert fri["cupcakes_count"] == 12

    sat = plans["2026-12-19"]
    assert Decimal(str(sat["total_cake_kg"])) == Decimal("0.00")
    assert sat["cookie_jars_count"] == 3
    assert sat["cupcakes_count"] == 10

    # OUTPUT 4: All 9 Customer Reply Drafts
    replies = client.get("/api/replies").json()
    reply_by_cust = {r["customer_name"]: r for r in replies}
    for name in ("Anjali", "Rohit", "Farhan", "Sneha", "Kavya", "Imran", "Divya", "Kiran", "Neha"):
        assert name in reply_by_cust
    assert "1,145" in reply_by_cust["Rohit"]["suggested_reply"]
    assert "confirm" in reply_by_cust["Sneha"]["suggested_reply"].lower()
    assert "pickup" in reply_by_cust["Imran"]["suggested_reply"].lower()

    # Validate Neha's time-confirmation UI flow (<24h blocked, >=24h allowed)
    bad_time = client.put(
        f"/api/orders/{neha['id']}",
        json={"fulfillment_time": "10:00", "confirm_time_satisfied": True},
    )
    assert bad_time.status_code == 400

    # RUN 4: Re-import the exact same Update 3 messages again -> 0 duplicates, 0 new payments, 0 modifications
    r4 = client.post(
        "/api/operations/run",
        json={
            "raw_text": UPDATE_3_TRANSCRIPT,
            "default_date": "2026-12-16",
            "source_label": "Run 4: Re-import Update 3",
        },
    ).json()
    assert r4["total_messages_received"] == 3
    assert r4["newly_processed_messages"] == 0
    assert r4["duplicate_messages_skipped"] == 3
    assert r4["orders_created"] == 0
    assert r4["orders_updated"] == 0
    assert r4["payments_recorded"] == 0

    # Verify totals did not drift on Run 4
    billing_r4 = client.get("/api/billing/summary").json()
    assert Decimal(str(billing_r4["total_active_order_value"])) == Decimal("7533.00")
    assert Decimal(str(billing_r4["total_advance_received"])) == Decimal("2145.00")
    assert Decimal(str(billing_r4["total_outstanding"])) == Decimal("5388.00")
