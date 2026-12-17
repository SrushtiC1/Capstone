from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def ensure_ist(dt: datetime) -> datetime:
    """Attach or convert a datetime into timezone-aware Asia/Kolkata (IST)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


class BusinessRuleError(ValueError):
    """Raised when an input violates BakeFlow AI business rules."""


TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")

# Canonical product catalog matching Section 6
PRODUCT_CATALOG: Dict[str, dict] = {
    "Chocolate Truffle Cake": {
        "code": "CHOC_TRUFFLE_CAKE",
        "category": "cake",
        "unit": "kg",
        "base_price": Decimal("800.00"),
        "eggless_surcharge_per_unit": Decimal("100.00"),
        "box_size": None,
        "box_price": None,
        "is_cake": True,
        "min_increment": Decimal("0.50"),
    },
    "Red Velvet Cake": {
        "code": "RED_VELVET_CAKE",
        "category": "cake",
        "unit": "kg",
        "base_price": Decimal("950.00"),
        "eggless_surcharge_per_unit": Decimal("100.00"),
        "box_size": None,
        "box_price": None,
        "is_cake": True,
        "min_increment": Decimal("0.50"),
    },
    "Brownie": {
        "code": "BROWNIE",
        "category": "pastry",
        "unit": "pieces",
        "base_price": Decimal("60.00"),
        "eggless_surcharge_per_unit": Decimal("0.00"),
        "box_size": None,
        "box_price": None,
        "is_cake": False,
        "min_increment": Decimal("1.00"),
    },
    "Cupcake": {
        "code": "CUPCAKE",
        "category": "pastry",
        "unit": "pieces",
        "base_price": Decimal("50.00"),
        "eggless_surcharge_per_unit": Decimal("0.00"),
        "box_size": 6,
        "box_price": Decimal("270.00"),
        "is_cake": False,
        "min_increment": Decimal("1.00"),
    },
    "Cookie Jar": {
        "code": "COOKIE_JAR",
        "category": "bakery",
        "unit": "pieces",
        "base_price": Decimal("350.00"),
        "eggless_surcharge_per_unit": Decimal("0.00"),
        "box_size": None,
        "box_price": None,
        "is_cake": False,
        "min_increment": Decimal("1.00"),
    },
}

REPEAT_CUSTOMERS = {"anjali", "farhan", "kavya"}
REPEAT_DISCOUNT_RATE = Decimal("0.10")
DELIVERY_CHARGE = Decimal("80.00")
FREE_DELIVERY_THRESHOLD = Decimal("1500.00")
MAX_DAILY_CAKE_KG = Decimal("4.00")
MIN_NOTICE_HOURS = 24


def round_money(value: Decimal) -> Decimal:
    """Round monetary amounts cleanly to 2 decimal places using ROUND_HALF_UP."""
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def normalize_product_name(name: str) -> str:
    """Map product aliases/variants to canonical product names."""
    cleaned = name.strip().lower()
    if any(k in cleaned for k in ("chocolate truffle", "choco truffle", "chocolate cake", "choco cake", "truffle cake")):
        return "Chocolate Truffle Cake"
    if "red velvet" in cleaned:
        return "Red Velvet Cake"
    if "brownie" in cleaned:
        return "Brownie"
    if "cupcake" in cleaned or "cup cake" in cleaned:
        return "Cupcake"
    if "cookie jar" in cleaned or "cookie" in cleaned:
        return "Cookie Jar"
    for canonical in PRODUCT_CATALOG:
        if canonical.lower() == cleaned:
            return canonical
    raise BusinessRuleError(f"Unknown product: {name}")


def validate_cake_quantity(quantity: Decimal) -> None:
    """Validate that cake quantities are positive and in 0.5 kg increments."""
    qty = Decimal(str(quantity))
    if qty <= ZERO:
        raise BusinessRuleError("Cake quantity must be greater than 0 kg.")
    if (qty % Decimal("0.5")) != ZERO:
        raise BusinessRuleError(
            f"Invalid cake quantity {qty} kg. Cakes can only be ordered in increments of 0.5 kg."
        )


def optimize_cupcake_pricing(quantity: int) -> Tuple[Decimal, int, int]:
    """
    Calculate the cheapest valid combination of 6-piece boxes (₹270) and individual cupcakes (₹50).
    Returns (total_cost, boxes_of_6, individual_cupcakes).
    """
    if quantity <= 0:
        raise BusinessRuleError("Cupcake quantity must be positive.")

    box_size = 6
    box_price = Decimal("270.00")
    unit_price = Decimal("50.00")

    best_cost: Optional[Decimal] = None
    best_boxes = 0
    best_singles = quantity

    max_boxes = quantity // box_size
    for boxes in range(max_boxes + 1):
        singles = quantity - (boxes * box_size)
        cost = round_money(Decimal(boxes) * box_price + Decimal(singles) * unit_price)
        if best_cost is None or cost < best_cost:
            best_cost = cost
            best_boxes = boxes
            best_singles = singles

    assert best_cost is not None
    return best_cost, best_boxes, best_singles


@dataclass
class PricedLineItem:
    product_name: str
    quantity: Decimal
    unit: str
    eggless: bool
    unit_price: Decimal
    surcharge_amount: Decimal
    line_total: Decimal
    is_cake: bool
    pricing_breakdown: str


@dataclass
class BillCalculation:
    items: List[PricedLineItem]
    item_subtotal: Decimal
    discount_amount: Decimal
    discounted_total: Decimal
    delivery_fee: Decimal
    final_amount: Decimal
    total_cake_kg: Decimal


def price_order_item(product_name: str, quantity: Decimal, eggless: bool = False) -> PricedLineItem:
    """Price a single item strictly according to BakeFlow business rules."""
    canonical = normalize_product_name(product_name)
    spec = PRODUCT_CATALOG[canonical]
    qty = Decimal(str(quantity))

    if qty <= ZERO:
        raise BusinessRuleError(f"Quantity for {canonical} must be greater than zero.")

    if spec["is_cake"]:
        validate_cake_quantity(qty)
        base_unit_price = spec["base_price"]
        surcharge_per_kg = spec["eggless_surcharge_per_unit"] if eggless else ZERO
        surcharge_total = round_money(surcharge_per_kg * qty)
        line_total = round_money((base_unit_price * qty) + surcharge_total)
        breakdown = json.dumps(
            {
                "type": "cake",
                "kg": str(qty),
                "rate_per_kg": str(base_unit_price),
                "eggless": eggless,
                "eggless_surcharge_per_kg": str(surcharge_per_kg),
                "surcharge_total": str(surcharge_total),
                "line_total": str(line_total),
            }
        )
        return PricedLineItem(
            product_name=canonical,
            quantity=qty,
            unit=spec["unit"],
            eggless=eggless,
            unit_price=base_unit_price,
            surcharge_amount=surcharge_total,
            line_total=line_total,
            is_cake=True,
            pricing_breakdown=breakdown,
        )

    # Non-cake items must be whole units
    if qty % Decimal("1") != ZERO:
        raise BusinessRuleError(f"Quantity for {canonical} must be a whole number.")
    int_qty = int(qty)

    if canonical == "Cupcake":
        line_total, boxes, singles = optimize_cupcake_pricing(int_qty)
        breakdown = json.dumps(
            {
                "type": "cupcake_optimized",
                "total_pieces": int_qty,
                "boxes_of_6": boxes,
                "box_price": "270.00",
                "individual_cupcakes": singles,
                "individual_price": "50.00",
                "line_total": str(line_total),
            }
        )
        return PricedLineItem(
            product_name=canonical,
            quantity=Decimal(int_qty),
            unit=spec["unit"],
            eggless=False,
            unit_price=spec["base_price"],
            surcharge_amount=ZERO,
            line_total=line_total,
            is_cake=False,
            pricing_breakdown=breakdown,
        )

    # Brownie or Cookie Jar
    unit_price = spec["base_price"]
    line_total = round_money(unit_price * Decimal(int_qty))
    breakdown = json.dumps(
        {
            "type": "unit",
            "pieces": int_qty,
            "unit_price": str(unit_price),
            "line_total": str(line_total),
        }
    )
    return PricedLineItem(
        product_name=canonical,
        quantity=Decimal(int_qty),
        unit=spec["unit"],
        eggless=False,
        unit_price=unit_price,
        surcharge_amount=ZERO,
        line_total=line_total,
        is_cake=False,
        pricing_breakdown=breakdown,
    )


def calculate_order_bill(
    raw_items: List[dict],
    is_repeat_customer: bool,
    fulfillment_type: str,
) -> BillCalculation:
    """Compute complete order bill with Decimal arithmetic."""
    if not raw_items:
        raise BusinessRuleError("Order must contain at least one item.")

    priced_items: List[PricedLineItem] = []
    item_subtotal = ZERO
    total_cake_kg = ZERO

    for raw in raw_items:
        item = price_order_item(
            product_name=raw["product_name"],
            quantity=Decimal(str(raw["quantity"])),
            eggless=bool(raw.get("eggless", False)),
        )
        priced_items.append(item)
        item_subtotal += item.line_total
        if item.is_cake:
            total_cake_kg += item.quantity

    item_subtotal = round_money(item_subtotal)
    discount_amount = (
        round_money(item_subtotal * REPEAT_DISCOUNT_RATE) if is_repeat_customer else ZERO
    )
    discounted_total = round_money(item_subtotal - discount_amount)

    ft = (fulfillment_type or "unspecified").lower().strip()
    if ft == "delivery":
        delivery_fee = ZERO if discounted_total >= FREE_DELIVERY_THRESHOLD else DELIVERY_CHARGE
    else:
        delivery_fee = ZERO

    final_amount = round_money(discounted_total + delivery_fee)

    return BillCalculation(
        items=priced_items,
        item_subtotal=item_subtotal,
        discount_amount=discount_amount,
        discounted_total=discounted_total,
        delivery_fee=delivery_fee,
        final_amount=final_amount,
        total_cake_kg=total_cake_kg.quantize(TWO_PLACES),
    )


@dataclass
class NoticeValidationResult:
    status: str  # passed | needs_time_confirmation | failed_same_day | failed_notice_period | failed_past_date | unknown
    is_rejected: bool
    needs_time_confirmation: bool
    reason: str
    fulfillment_datetime: Optional[datetime] = None


def parse_time_str(time_str: Optional[str]) -> Optional[time]:
    """Parse HH:MM, H:MM, 12h AM/PM, or natural time-of-day words into datetime.time."""
    if not time_str:
        return None
    cleaned = time_str.strip()
    lower = cleaned.lower()
    if lower in ("morning", "am"):
        return time(10, 0)
    if lower in ("afternoon", "noon", "lunch"):
        return time(14, 0)
    if lower in ("evening", "eve"):
        return time(18, 0)
    if lower in ("night",):
        return time(20, 0)
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I %p", "%I:%M%p", "%I%p"):
        try:
            return datetime.strptime(cleaned, fmt).time()
        except ValueError:
            continue
    return None


def validate_notice_period(
    message_timestamp: datetime,
    fulfillment_date: Optional[date],
    fulfillment_time: Optional[str],
    notice_hours: int = MIN_NOTICE_HOURS,
) -> NoticeValidationResult:
    """
    Validate 24-hour advance notice rule using timezone-aware Asia/Kolkata datetimes.
    Formula: Notice Duration = Requested Fulfillment Datetime - Original Message Datetime.
    - Exactly 24 hours or more: Valid.
    - Less than 24 hours: Invalid.
    - Missing fulfillment time (when >= 24h is still possible on that date): Pending Confirmation.
    """
    if fulfillment_date is None:
        return NoticeValidationResult(
            status="unknown",
            is_rejected=False,
            needs_time_confirmation=True,
            reason="Fulfillment date is not specified; clarification required.",
        )

    msg_dt_ist = ensure_ist(message_timestamp)
    msg_date = msg_dt_ist.date()

    if fulfillment_date < msg_date:
        return NoticeValidationResult(
            status="failed_past_date",
            is_rejected=True,
            needs_time_confirmation=False,
            reason=f"Requested date {fulfillment_date.isoformat()} is in the past (IST).",
        )

    parsed_time = parse_time_str(fulfillment_time)

    if parsed_time is not None:
        fulfillment_dt_ist = datetime.combine(fulfillment_date, parsed_time, tzinfo=IST)
        delta = fulfillment_dt_ist - msg_dt_ist
        if delta < timedelta(hours=notice_hours):
            hours_given = round(delta.total_seconds() / 3600.0, 1)
            is_same_day = fulfillment_date == msg_date
            return NoticeValidationResult(
                status="failed_same_day" if is_same_day else "failed_notice_period",
                is_rejected=True,
                needs_time_confirmation=False,
                reason=(
                    f"Same-day order violates the mandatory {notice_hours}-hour advance notice rule "
                    f"({hours_given}h notice given)."
                    if is_same_day
                    else f"Only {hours_given}h notice provided; minimum {notice_hours}h required."
                ),
                fulfillment_datetime=fulfillment_dt_ist.replace(tzinfo=None),
            )
        return NoticeValidationResult(
            status="passed",
            is_rejected=False,
            needs_time_confirmation=False,
            reason=f"24-hour notice rule satisfied ({fulfillment_dt_ist.strftime('%Y-%m-%d %H:%M IST')}).",
            fulfillment_datetime=fulfillment_dt_ist.replace(tzinfo=None),
        )

    # Time is unspecified: evaluate earliest & latest possible IST times on fulfillment_date
    earliest_dt_ist = datetime.combine(fulfillment_date, time(0, 0), tzinfo=IST)
    latest_dt_ist = datetime.combine(fulfillment_date, time(23, 59, 59), tzinfo=IST)

    if (latest_dt_ist - msg_dt_ist) < timedelta(hours=notice_hours):
        return NoticeValidationResult(
            status="failed_same_day",
            is_rejected=True,
            needs_time_confirmation=False,
            reason="Same-day order cannot satisfy the mandatory 24-hour advance notice rule.",
            fulfillment_datetime=None,
        )

    if (earliest_dt_ist - msg_dt_ist) < timedelta(hours=notice_hours):
        min_valid_dt = msg_dt_ist + timedelta(hours=notice_hours)
        return NoticeValidationResult(
            status="needs_time_confirmation",
            is_rejected=False,
            needs_time_confirmation=True,
            reason=(
                f"Fulfillment time on {fulfillment_date.isoformat()} is unspecified. "
                f"Confirm time at or after {min_valid_dt.strftime('%H:%M IST')} on "
                f"{min_valid_dt.date().isoformat()} to satisfy the 24-hour notice rule."
            ),
            fulfillment_datetime=None,
        )

    return NoticeValidationResult(
        status="passed",
        is_rejected=False,
        needs_time_confirmation=False,
        reason="24-hour notice rule satisfied for any time on the requested date (IST).",
        fulfillment_datetime=None,
    )


@dataclass
class CapacityCheckResult:
    existing_cake_kg: Decimal
    added_cake_kg: Decimal
    total_cake_kg: Decimal
    max_capacity_kg: Decimal
    remaining_capacity_kg: Decimal
    excess_cake_kg: Decimal
    utilization_pct: float
    over_capacity: bool


def evaluate_daily_cake_capacity(
    existing_cake_kg: Decimal,
    added_cake_kg: Decimal = ZERO,
    max_capacity_kg: Decimal = MAX_DAILY_CAKE_KG,
) -> CapacityCheckResult:
    """Evaluate 4 kg daily cake production limit (non-cake items excluded)."""
    existing = Decimal(str(existing_cake_kg)).quantize(TWO_PLACES)
    added = Decimal(str(added_cake_kg)).quantize(TWO_PLACES)
    total = (existing + added).quantize(TWO_PLACES)
    remaining = max(ZERO, max_capacity_kg - total).quantize(TWO_PLACES)
    excess = max(ZERO, total - max_capacity_kg).quantize(TWO_PLACES)
    utilization = float((total / max_capacity_kg) * Decimal("100")) if max_capacity_kg > ZERO else 0.0
    return CapacityCheckResult(
        existing_cake_kg=existing,
        added_cake_kg=added,
        total_cake_kg=total,
        max_capacity_kg=max_capacity_kg,
        remaining_capacity_kg=remaining,
        excess_cake_kg=excess,
        utilization_pct=round(utilization, 1),
        over_capacity=total > max_capacity_kg,
    )


def validate_payment_amount(amount: Decimal, outstanding_amount: Decimal) -> Decimal:
    """Ensure payment is positive and does not exceed outstanding dues."""
    amt = round_money(Decimal(str(amount)))
    due = round_money(Decimal(str(outstanding_amount)))
    if amt <= ZERO:
        raise BusinessRuleError("Payment amount must be greater than ₹0.00.")
    if amt > due:
        raise BusinessRuleError(
            f"Payment amount ₹{amt} exceeds outstanding balance of ₹{due}."
        )
    return amt
