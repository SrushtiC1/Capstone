from __future__ import annotations

from decimal import Decimal
import json


CHALLENGE_TRANSCRIPT = """09:02 Anjali:
"Hi Meera, 1 kg chocolate truffle for tomorrow evening, pickup. Thanks!"

09:15 Rohit:
"need half kg red velvet eggless + 6 cupcakes, deliver to HSR on fri"

09:40 Farhan:
"Same as last time pls"

10:05 Kavya:
"2 kg choco truffle for my son's bday tmrw, delivery to Jayanagar 4th block. also 12 brownies"

10:30 Sneha:
"Do you do gluten free?"

11:10 Rohit:
"sorry make the cupcakes 12 not 6"

11:45 Imran:
"one and a half kg red velvet, tomorrow, pickup"

12:20 Divya:
"3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala"

13:05 Anjali:
"Meera cancel my order please, plans changed"

14:30 Kiran:
"1 kg chocolate cake today 7pm deliver possible?"

15:00 Divya:
"3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala"

16:10 Kavya:
"Paid 1000 advance on GPay"
"""


def test_rerunnable_daily_operations_runs_1_2_3(client):
    # RUN 1 already seeded initial challenge dataset as RUN-0001
    overview1 = client.get("/api/operations").json()
    assert overview1["last_run"]["run_code"] == "RUN-0001"
    assert Decimal(str(overview1["billing_summary"]["total_active_order_value"])) == Decimal("6178.00")
    assert Decimal(str(overview1["billing_summary"]["total_advance_received"])) == Decimal("1000.00")

    # RUN 2: Import the exact same 12 challenge messages again WITHOUT message_id
    run2_resp = client.post(
        "/api/operations/run",
        json={
            "raw_text": CHALLENGE_TRANSCRIPT,
            "default_date": "2026-12-16",
            "source_label": "Run 2: Duplicate Replay Test",
        },
    )
    assert run2_resp.status_code == 200
    run2 = run2_resp.json()
    assert run2["total_messages_received"] == 12
    assert run2["newly_processed_messages"] == 0
    assert run2["duplicate_messages_skipped"] == 12
    assert run2["orders_created"] == 0
    assert run2["payments_recorded"] == 0

    # Verify zero duplicate orders or duplicate payments
    billing_after_run2 = client.get("/api/billing/summary").json()
    assert Decimal(str(billing_after_run2["total_active_order_value"])) == Decimal("6178.00")
    assert Decimal(str(billing_after_run2["total_advance_received"])) == Decimal("1000.00")
    assert len(client.get("/api/orders").json()) == 6  # Anjali, Rohit, Kavya, Imran, Divya, Kiran

    # RUN 3: Import new evening messages without explicit timestamps
    run3_resp = client.post(
        "/api/operations/run",
        json={
            "raw_text": (
                "Rohit: Please change my cupcakes from 12 to 18.\n"
                "Kavya: I have paid another 500 on GPay.\n"
                "New customer: 1 kg chocolate truffle for Sunday pickup."
            ),
            "default_date": "2026-12-16",
            "source_label": "Run 3: Evening Update Batch",
        },
    )
    assert run3_resp.status_code == 200
    run3 = run3_resp.json()
    assert run3["total_messages_received"] == 3
    assert run3["newly_processed_messages"] == 3
    assert run3["duplicate_messages_skipped"] == 0
    assert run3["orders_updated"] == 1
    assert run3["payments_recorded"] == 1
    assert run3["orders_created"] == 1

    # Verify Rohit's existing order updated from 12 to 18 cupcakes
    orders = client.get("/api/orders").json()
    rohit_orders = [o for o in orders if o["customer_name"] == "Rohit"]
    assert len(rohit_orders) == 1
    rohit = rohit_orders[0]
    rohit_cupcakes = next(i for i in rohit["items"] if i["product_name"] == "Cupcake")
    assert Decimal(str(rohit_cupcakes["quantity"])) == Decimal("18")
    # 0.5 kg Red Velvet Eggless (525) + 3 boxes * 270 (810) + 80 delivery = 1415.00
    assert Decimal(str(rohit["final_amount"])) == Decimal("1415.00")

    # Verify Kavya's total advance is ₹1,500 (not ₹500!) and due is ₹588
    kavya = next(o for o in orders if o["customer_name"] == "Kavya")
    assert Decimal(str(kavya["paid_amount"])) == Decimal("1500.00")
    assert Decimal(str(kavya["outstanding_amount"])) == Decimal("588.00")
    assert len(kavya["payments"]) == 2

    # Verify New customer order created for Sunday (2026-12-20) pickup
    new_cust = next(o for o in orders if o["customer_name"] == "New customer")
    assert new_cust["status"] == "Confirmed"
    assert new_cust["fulfillment_date"] == "2026-12-20"
    assert new_cust["fulfillment_type"] == "pickup"
    assert Decimal(str(new_cust["final_amount"])) == Decimal("800.00")

    # Verify historical orders remained intact (7 total orders now)
    assert len(orders) == 7

    # Verify updated totals: 1415 + 2088 + 1425 + 1520 + 800 = 7248.00
    billing_after_run3 = client.get("/api/billing/summary").json()
    assert Decimal(str(billing_after_run3["total_active_order_value"])) == Decimal("7248.00")
    assert Decimal(str(billing_after_run3["total_advance_received"])) == Decimal("1500.00")
    assert Decimal(str(billing_after_run3["total_outstanding"])) == Decimal("5748.00")

    # Verify Sunday 2026-12-20 baking schedule updated
    sun_plan = next(d for d in run3["baking_schedule"] if d["date"] == "2026-12-20")
    assert Decimal(str(sun_plan["total_cake_kg"])) == Decimal("1.00")
    assert sun_plan["utilization_pct"] == 25.0


def test_reprocess_refresh_plan_and_file_upload(client):
    # Test Reprocess Messages idempotency
    reproc = client.post("/api/operations/reprocess")
    assert reproc.status_code == 200
    reproc_data = reproc.json()
    assert reproc_data["newly_processed_messages"] == 0
    assert reproc_data["orders_created"] == 0
    assert reproc_data["payments_recorded"] == 0

    # Test Refresh Business Plan
    refresh = client.post("/api/operations/refresh-plan")
    assert refresh.status_code == 200
    refresh_data = refresh.json()
    assert refresh_data["run_type"] == "refresh_plan"
    assert len(refresh_data["baking_schedule"]) >= 4

    # Test JSON file upload deduplication
    sample_json = json.dumps(
        {
            "messages": [
                {
                    "customer_name": "Meenakshi",
                    "timestamp": "2026-12-16T18:30:00",
                    "text": "6 brownies for Saturday pickup",
                }
            ]
        }
    ).encode("utf-8")
    upload_resp = client.post(
        "/api/operations/upload",
        files={"file": ("evening_chat.json", sample_json, "application/json")},
    )
    assert upload_resp.status_code == 200
    up_data = upload_resp.json()
    assert up_data["orders_created"] == 1
    assert up_data["newly_processed_messages"] == 1
