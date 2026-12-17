from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Dict, List
from sqlalchemy.orm import Session

from app.models import (
    BusinessRule,
    Customer,
    DailyOperationRun,
    Order,
    OrderEvent,
    OrderItem,
    Payment,
    Product,
    ReplyDraft,
    WhatsAppMessage,
)
from app.services.business_rules import (
    DELIVERY_CHARGE,
    FREE_DELIVERY_THRESHOLD,
    MAX_DAILY_CAKE_KG,
    MIN_NOTICE_HOURS,
    PRODUCT_CATALOG,
    REPEAT_CUSTOMERS,
    REPEAT_DISCOUNT_RATE,
)
from app.services.operations_service import execute_daily_operations_run


INITIAL_CHALLENGE_MESSAGES: List[Dict] = [
    {
        "message_id": "seed_msg_01",
        "customer_name": "Anjali",
        "timestamp": datetime(2026, 12, 16, 9, 2),
        "text": "Hi Meera, 1 kg chocolate truffle for tomorrow evening, pickup. Thanks!",
    },
    {
        "message_id": "seed_msg_02",
        "customer_name": "Rohit",
        "timestamp": datetime(2026, 12, 16, 9, 15),
        "text": "need half kg red velvet eggless + 6 cupcakes, deliver to HSR on fri",
    },
    {
        "message_id": "seed_msg_03",
        "customer_name": "Farhan",
        "timestamp": datetime(2026, 12, 16, 9, 40),
        "text": "Same as last time pls",
    },
    {
        "message_id": "seed_msg_04",
        "customer_name": "Kavya",
        "timestamp": datetime(2026, 12, 16, 10, 5),
        "text": "2 kg choco truffle for my son's bday tmrw, delivery to Jayanagar 4th block. also 12 brownies",
    },
    {
        "message_id": "seed_msg_05",
        "customer_name": "Sneha",
        "timestamp": datetime(2026, 12, 16, 10, 30),
        "text": "Do you do gluten free?",
    },
    {
        "message_id": "seed_msg_06",
        "customer_name": "Rohit",
        "timestamp": datetime(2026, 12, 16, 11, 10),
        "text": "sorry make the cupcakes 12 not 6",
    },
    {
        "message_id": "seed_msg_07",
        "customer_name": "Imran",
        "timestamp": datetime(2026, 12, 16, 11, 45),
        "text": "one and a half kg red velvet, tomorrow, pickup",
    },
    {
        "message_id": "seed_msg_08",
        "customer_name": "Divya",
        "timestamp": datetime(2026, 12, 16, 12, 20),
        "text": "3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala",
    },
    {
        "message_id": "seed_msg_09",
        "customer_name": "Anjali",
        "timestamp": datetime(2026, 12, 16, 13, 5),
        "text": "Meera cancel my order please, plans changed",
    },
    {
        "message_id": "seed_msg_10",
        "customer_name": "Kiran",
        "timestamp": datetime(2026, 12, 16, 14, 30),
        "text": "1 kg chocolate cake today 7pm deliver possible?",
    },
    {
        "message_id": "seed_msg_11",
        "customer_name": "Divya",
        "timestamp": datetime(2026, 12, 16, 15, 0),
        "text": "3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala",
    },
    {
        "message_id": "seed_msg_12",
        "customer_name": "Kavya",
        "timestamp": datetime(2026, 12, 16, 16, 10),
        "text": "Paid 1000 advance on GPay",
    },
]


def ensure_catalog_and_rules(db: Session) -> None:
    """Seed canonical products, business rules, and repeat customers idempotently."""
    for name, spec in PRODUCT_CATALOG.items():
        existing = db.query(Product).filter(Product.code == spec["code"]).first()
        if not existing:
            db.add(
                Product(
                    code=spec["code"],
                    name=name,
                    category=spec["category"],
                    unit=spec["unit"],
                    base_price=spec["base_price"],
                    eggless_surcharge_per_unit=spec["eggless_surcharge_per_unit"],
                    box_size=spec["box_size"],
                    box_price=spec["box_price"],
                    is_cake=spec["is_cake"],
                    min_increment=spec["min_increment"],
                    active=True,
                )
            )

    rules = [
        ("max_daily_cake_kg", str(MAX_DAILY_CAKE_KG), "Maximum daily cake production capacity in kg."),
        ("notice_hours", str(MIN_NOTICE_HOURS), "Minimum advance notice required in hours."),
        ("delivery_charge", str(DELIVERY_CHARGE), "Standard delivery fee in INR when below threshold."),
        ("free_delivery_threshold", str(FREE_DELIVERY_THRESHOLD), "Discounted item total for free delivery."),
        ("repeat_discount_rate", str(REPEAT_DISCOUNT_RATE), "Repeat customer discount rate (10%)."),
        ("eggless_surcharge_per_kg", "100.00", "Surcharge per kg for eggless cakes."),
        ("gluten_free_available", "false", "Whether Meera has confirmed gluten-free baking capability."),
    ]
    for key, val, desc in rules:
        existing_rule = db.query(BusinessRule).filter(BusinessRule.key == key).first()
        if not existing_rule:
            db.add(BusinessRule(key=key, value=val, description=desc))

    for repeat_name in sorted(REPEAT_CUSTOMERS):
        display_name = repeat_name.capitalize()
        existing_cust = db.query(Customer).filter(Customer.name_lower == repeat_name).first()
        if not existing_cust:
            db.add(
                Customer(
                    name=display_name,
                    name_lower=repeat_name,
                    is_repeat_customer=True,
                    discount_rate=REPEAT_DISCOUNT_RATE,
                    notes="Eligible for 10% repeat customer discount.",
                )
            )
    db.flush()


def seed_initial_data_if_empty(db: Session) -> bool:
    """Seed products, rules, repeat customers, and initial 12 WhatsApp messages if DB is empty."""
    ensure_catalog_and_rules(db)
    existing_msg_count = db.query(WhatsAppMessage).count()
    if existing_msg_count > 0:
        db.commit()
        return False

    execute_daily_operations_run(
        db=db,
        messages=INITIAL_CHALLENGE_MESSAGES,
        run_type="import_and_process",
        source_label="Run 1: Initial Challenge Dataset",
        auto_commit=True,
    )
    return True


def reset_demo_data(db: Session) -> None:
    """Wipe transactional data and re-seed the initial challenge dataset cleanly."""
    db.query(DailyOperationRun).delete()
    db.query(OrderEvent).delete()
    db.query(ReplyDraft).delete()
    db.query(Payment).delete()
    db.query(WhatsAppMessage).delete()
    db.query(OrderItem).delete()
    db.query(Order).delete()
    db.query(Customer).delete()
    db.commit()

    ensure_catalog_and_rules(db)
    execute_daily_operations_run(
        db=db,
        messages=INITIAL_CHALLENGE_MESSAGES,
        run_type="import_and_process",
        source_label="Run 1: Initial Challenge Dataset",
        auto_commit=True,
    )
