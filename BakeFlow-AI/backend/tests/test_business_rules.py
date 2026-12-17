from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import pytest

from app.services.business_rules import (
    BusinessRuleError,
    calculate_order_bill,
    evaluate_daily_cake_capacity,
    optimize_cupcake_pricing,
    price_order_item,
    validate_cake_quantity,
    validate_notice_period,
    validate_payment_amount,
)


def test_product_pricing_and_eggless_surcharge():
    choc = price_order_item("Chocolate Truffle Cake", Decimal("1.0"), eggless=False)
    assert choc.line_total == Decimal("800.00")

    rv_eggless = price_order_item("Red Velvet Cake", Decimal("0.5"), eggless=True)
    # 0.5 * (950 + 100) = 525.00
    assert rv_eggless.surcharge_amount == Decimal("50.00")
    assert rv_eggless.line_total == Decimal("525.00")

    brownie = price_order_item("Brownie", Decimal("12"))
    assert brownie.line_total == Decimal("720.00")

    jar = price_order_item("Cookie Jar", Decimal("3"))
    assert jar.line_total == Decimal("1050.00")


def test_cupcake_box_optimization():
    cost6, b6, s6 = optimize_cupcake_pricing(6)
    assert (cost6, b6, s6) == (Decimal("270.00"), 1, 0)

    cost10, b10, s10 = optimize_cupcake_pricing(10)
    assert (cost10, b10, s10) == (Decimal("470.00"), 1, 4)

    cost12, b12, s12 = optimize_cupcake_pricing(12)
    assert (cost12, b12, s12) == (Decimal("540.00"), 2, 0)

    cost5, b5, s5 = optimize_cupcake_pricing(5)
    assert (cost5, b5, s5) == (Decimal("250.00"), 0, 5)


def test_repeat_customer_discount_and_delivery_thresholds():
    # Kavya: 2 kg choco (1600) + 12 brownies (720) = 2320; 10% = 232; discounted = 2088; >= 1500 -> free delivery
    bill_kavya = calculate_order_bill(
        [
            {"product_name": "Chocolate Truffle Cake", "quantity": 2, "eggless": False},
            {"product_name": "Brownie", "quantity": 12, "eggless": False},
        ],
        is_repeat_customer=True,
        fulfillment_type="delivery",
    )
    assert bill_kavya.item_subtotal == Decimal("2320.00")
    assert bill_kavya.discount_amount == Decimal("232.00")
    assert bill_kavya.discounted_total == Decimal("2088.00")
    assert bill_kavya.delivery_fee == Decimal("0.00")
    assert bill_kavya.final_amount == Decimal("2088.00")

    # Rohit: 0.5 kg red velvet eggless (525) + 12 cupcakes (540) = 1065; no discount; delivery = 80 -> 1145
    bill_rohit = calculate_order_bill(
        [
            {"product_name": "Red Velvet Cake", "quantity": 0.5, "eggless": True},
            {"product_name": "Cupcake", "quantity": 12, "eggless": False},
        ],
        is_repeat_customer=False,
        fulfillment_type="delivery",
    )
    assert bill_rohit.item_subtotal == Decimal("1065.00")
    assert bill_rohit.delivery_fee == Decimal("80.00")
    assert bill_rohit.final_amount == Decimal("1145.00")


def test_free_pickup():
    bill_pickup = calculate_order_bill(
        [{"product_name": "Red Velvet Cake", "quantity": 1.5, "eggless": False}],
        is_repeat_customer=False,
        fulfillment_type="pickup",
    )
    assert bill_pickup.item_subtotal == Decimal("1425.00")
    assert bill_pickup.delivery_fee == Decimal("0.00")
    assert bill_pickup.final_amount == Decimal("1425.00")


def test_cake_quantity_increment_validation():
    validate_cake_quantity(Decimal("0.5"))
    validate_cake_quantity(Decimal("1.5"))
    with pytest.raises(BusinessRuleError):
        validate_cake_quantity(Decimal("0.3"))
    with pytest.raises(BusinessRuleError):
        validate_cake_quantity(Decimal("1.25"))
    with pytest.raises(BusinessRuleError):
        validate_cake_quantity(Decimal("0"))


def test_24_hour_notice_and_same_day_rejection():
    msg_ts = datetime(2026, 12, 16, 14, 30)

    # Same-day order rejected
    same_day = validate_notice_period(msg_ts, date(2026, 12, 16), "19:00")
    assert same_day.is_rejected is True
    assert same_day.status == "failed_same_day"

    # Next day with unknown time flagged for time confirmation
    next_day_no_time = validate_notice_period(datetime(2026, 12, 16, 10, 5), date(2026, 12, 17), None)
    assert next_day_no_time.is_rejected is False
    assert next_day_no_time.needs_time_confirmation is True
    assert next_day_no_time.status == "needs_time_confirmation"

    # Next day evening (> 24h) passes
    next_day_evening = validate_notice_period(datetime(2026, 12, 16, 9, 2), date(2026, 12, 17), "18:00")
    assert next_day_evening.is_rejected is False
    assert next_day_evening.needs_time_confirmation is False
    assert next_day_evening.status == "passed"

    # Two days later without time passes
    two_days = validate_notice_period(datetime(2026, 12, 16, 9, 15), date(2026, 12, 18), None)
    assert two_days.is_rejected is False
    assert two_days.needs_time_confirmation is False
    assert two_days.status == "passed"


def test_four_kg_capacity_rule():
    # Exactly 4.0 kg allowed
    ok = evaluate_daily_cake_capacity(Decimal("3.5"), Decimal("0.5"))
    assert ok.total_cake_kg == Decimal("4.00")
    assert ok.remaining_capacity_kg == Decimal("0.00")
    assert ok.utilization_pct == 100.0
    assert ok.over_capacity is False

    # 4.5 kg triggers over capacity
    over = evaluate_daily_cake_capacity(Decimal("3.5"), Decimal("1.0"))
    assert over.total_cake_kg == Decimal("4.50")
    assert over.over_capacity is True


def test_payment_validation_prevents_overpayment():
    assert validate_payment_amount(Decimal("1000"), Decimal("2088.00")) == Decimal("1000.00")
    with pytest.raises(BusinessRuleError):
        validate_payment_amount(Decimal("2500"), Decimal("2088.00"))
    with pytest.raises(BusinessRuleError):
        validate_payment_amount(Decimal("0"), Decimal("1000.00"))
