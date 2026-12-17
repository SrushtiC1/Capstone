from __future__ import annotations

from decimal import Decimal


def test_initial_challenge_dataset_financial_and_order_accuracy(client):
    # Verify Billing Summary
    billing_resp = client.get("/api/billing/summary")
    assert billing_resp.status_code == 200
    billing = billing_resp.json()

    assert Decimal(str(billing["total_active_order_value"])) == Decimal("6178.00")
    assert Decimal(str(billing["total_advance_received"])) == Decimal("1000.00")
    assert Decimal(str(billing["total_outstanding"])) == Decimal("5178.00")

    # Verify individual customer orders
    orders_resp = client.get("/api/orders")
    assert orders_resp.status_code == 200
    orders = orders_resp.json()

    by_customer = {}
    for o in orders:
        by_customer.setdefault(o["customer_name"], []).append(o)

    # Anjali: 1 order, Cancelled, ₹0 revenue contribution
    assert len(by_customer["Anjali"]) == 1
    anjali = by_customer["Anjali"][0]
    assert anjali["status"] == "Cancelled"

    # Rohit: 1 order, 12 cupcakes (not 6), 0.5 kg red velvet eggless, ₹1,145
    assert len(by_customer["Rohit"]) == 1
    rohit = by_customer["Rohit"][0]
    assert rohit["status"] == "Confirmed"
    assert Decimal(str(rohit["item_subtotal"])) == Decimal("1065.00")
    assert Decimal(str(rohit["delivery_fee"])) == Decimal("80.00")
    assert Decimal(str(rohit["final_amount"])) == Decimal("1145.00")
    cupcake_items = [i for i in rohit["items"] if i["product_name"] == "Cupcake"]
    assert len(cupcake_items) == 1
    assert Decimal(str(cupcake_items[0]["quantity"])) == Decimal("12")

    # Kavya: 1 order, ₹2,088 final, ₹1,000 GPay advance once, ₹1,088 due, time confirmation pending
    assert len(by_customer["Kavya"]) == 1
    kavya = by_customer["Kavya"][0]
    assert kavya["status"] == "Pending Confirmation"
    assert kavya["needs_time_confirmation"] is True
    assert Decimal(str(kavya["item_subtotal"])) == Decimal("2320.00")
    assert Decimal(str(kavya["discount_amount"])) == Decimal("232.00")
    assert Decimal(str(kavya["delivery_fee"])) == Decimal("0.00")
    assert Decimal(str(kavya["final_amount"])) == Decimal("2088.00")
    assert Decimal(str(kavya["paid_amount"])) == Decimal("1000.00")
    assert Decimal(str(kavya["outstanding_amount"])) == Decimal("1088.00")
    assert len(kavya["payments"]) == 1
    assert kavya["payments"][0]["payment_method"] == "GPay"

    # Imran: 1 order, 1.5 kg Red Velvet pickup, ₹1,425
    assert len(by_customer["Imran"]) == 1
    imran = by_customer["Imran"][0]
    assert Decimal(str(imran["final_amount"])) == Decimal("1425.00")
    assert Decimal(str(imran["delivery_fee"])) == Decimal("0.00")

    # Divya: ONLY 1 order (duplicate message merged), 3 cookie jars + 10 cupcakes = ₹1,520, free delivery
    assert len(by_customer["Divya"]) == 1
    divya = by_customer["Divya"][0]
    assert divya["status"] == "Confirmed"
    assert Decimal(str(divya["item_subtotal"])) == Decimal("1520.00")
    assert Decimal(str(divya["delivery_fee"])) == Decimal("0.00")
    assert Decimal(str(divya["final_amount"])) == Decimal("1520.00")

    # Kiran: Rejected (same-day order)
    assert len(by_customer["Kiran"]) == 1
    kiran = by_customer["Kiran"][0]
    assert kiran["status"] == "Rejected"

    # Farhan & Sneha: NO invented orders!
    assert "Farhan" not in by_customer
    assert "Sneha" not in by_customer


def test_initial_challenge_messages_and_replies(client):
    msgs_resp = client.get("/api/messages")
    assert msgs_resp.status_code == 200
    msgs = msgs_resp.json()
    assert len(msgs) == 12

    by_id = {m["external_message_id"]: m for m in msgs}
    assert by_id["seed_msg_03"]["customer_name"] == "Farhan"
    assert by_id["seed_msg_03"]["processing_status"] == "pending_clarification"
    assert by_id["seed_msg_05"]["customer_name"] == "Sneha"
    assert by_id["seed_msg_05"]["processing_status"] == "ignored_inquiry"
    assert by_id["seed_msg_11"]["customer_name"] == "Divya"
    assert by_id["seed_msg_11"]["processing_status"] == "duplicate_merged"

    # Reply queue includes Farhan, Sneha, Kiran, Kavya, Rohit, Divya, Anjali
    replies_resp = client.get("/api/replies")
    assert replies_resp.status_code == 200
    replies = replies_resp.json()
    reply_names = {r["customer_name"] for r in replies}
    assert {"Farhan", "Sneha", "Kiran", "Kavya", "Rohit", "Divya", "Anjali"}.issubset(reply_names)
    # Sneha's reply must never claim gluten-free availability
    sneha_reply = next(r for r in replies if r["customer_name"] == "Sneha")
    assert "confirm" in sneha_reply["suggested_reply"].lower()


def test_initial_baking_plan_accuracy(client):
    plan_resp = client.get("/api/baking-plan?target_date=2026-12-16&days=4")
    assert plan_resp.status_code == 200
    plans = {p["date"]: p for p in plan_resp.json()}

    # Thursday, 17 Dec: 3.5 kg total (2 kg Choc Truffle + 1.5 kg Red Velvet), 0.5 kg remaining, 87.5%, 12 brownies
    thu = plans["2026-12-17"]
    assert Decimal(str(thu["total_cake_kg"])) == Decimal("3.50")
    assert Decimal(str(thu["remaining_capacity_kg"])) == Decimal("0.50")
    assert thu["utilization_pct"] == 87.5
    assert thu["over_capacity"] is False
    assert thu["brownies_count"] == 12

    # Friday, 18 Dec: 0.5 kg Red Velvet Eggless, 12 cupcakes
    fri = plans["2026-12-18"]
    assert Decimal(str(fri["total_cake_kg"])) == Decimal("0.50")
    assert Decimal(str(fri["remaining_capacity_kg"])) == Decimal("3.50")
    assert fri["utilization_pct"] == 12.5
    assert fri["cupcakes_count"] == 12

    # Saturday, 19 Dec: 0 kg cakes, 3 cookie jars, 10 cupcakes
    sat = plans["2026-12-19"]
    assert Decimal(str(sat["total_cake_kg"])) == Decimal("0.00")
    assert sat["cookie_jars_count"] == 3
    assert sat["cupcakes_count"] == 10


def test_idempotent_reprocessing_and_new_payment_and_cancellation(client):
    # Re-sending Kavya's identical message_id must not create another payment or order
    dup_resp = client.post(
        "/api/messages/process",
        json={
            "messages": [
                {
                    "message_id": "seed_msg_12",
                    "customer_name": "Kavya",
                    "timestamp": "2026-12-16T16:10:00",
                    "text": "Paid 1000 advance on GPay",
                }
            ]
        },
    )
    assert dup_resp.status_code == 200
    billing = client.get("/api/billing/summary").json()
    assert Decimal(str(billing["total_advance_received"])) == Decimal("1000.00")

    # Record partial payment for Rohit (₹500 UPI) and check updated dues
    orders = client.get("/api/orders").json()
    rohit = next(o for o in orders if o["customer_name"] == "Rohit")
    pay_resp = client.post(
        "/api/payments",
        json={
            "order_id": rohit["id"],
            "amount": 500,
            "payment_method": "UPI",
            "reference_note": "Partial advance",
        },
    )
    assert pay_resp.status_code == 201
    billing_after = client.get("/api/billing/summary").json()
    assert Decimal(str(billing_after["total_advance_received"])) == Decimal("1500.00")
    assert Decimal(str(billing_after["total_outstanding"])) == Decimal("4678.00")

    # Overpayment must be blocked
    overpay = client.post(
        "/api/payments",
        json={
            "order_id": rohit["id"],
            "amount": 5000,
            "payment_method": "Cash",
        },
    )
    assert overpay.status_code == 400


def test_manual_review_resolution_and_order_cancellation_updates_plan(client):
    # Resolve Farhan's uncertain "Same as last time pls" message via manual review
    msgs = client.get("/api/messages").json()
    farhan_msg = next(m for m in msgs if m["customer_name"] == "Farhan")
    resolve_resp = client.post(
        f"/api/messages/{farhan_msg['id']}/resolve",
        json={
            "items": [{"product_name": "Brownie", "quantity": 6, "eggless": False}],
            "fulfillment_date": "2026-12-19",
            "fulfillment_type": "pickup",
        },
    )
    assert resolve_resp.status_code == 200
    resolved = resolve_resp.json()
    assert resolved["processing_status"] == "processed"
    assert resolved["linked_order_id"] is not None

    # Farhan is a repeat customer -> 6 * 60 = 360 - 10% = 324, pickup free
    farhan_order = client.get(f"/api/orders/{resolved['linked_order_id']}").json()
    assert Decimal(str(farhan_order["final_amount"])) == Decimal("324.00")

    # Now cancel Farhan's order and verify billing returns to ₹6,178
    cancel_resp = client.post(f"/api/orders/{farhan_order['id']}/cancel", json={"reason": "Test cancel"})
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "Cancelled"
    billing = client.get("/api/billing/summary").json()
    assert Decimal(str(billing["total_active_order_value"])) == Decimal("6178.00")

