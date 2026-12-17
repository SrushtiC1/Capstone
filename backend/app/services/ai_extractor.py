from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Literal, Optional

import httpx
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:  # pragma: no cover
    genai = None
    genai_types = None

logger = logging.getLogger(__name__)


WEEKDAY_MAP = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}

WORD_NUMBERS = {
    "half": 0.5,
    "a half": 0.5,
    "one and a half": 1.5,
    "one and half": 1.5,
    "two and a half": 2.5,
    "two and half": 2.5,
    "three and a half": 3.5,
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "dozen": 12.0,
    "a dozen": 12.0,
}


@dataclass
class ExtractedOrderItem:
    product: str
    quantity: float
    unit: str
    eggless: bool = False
    action: str = "add"  # add | replace


@dataclass
class ExtractedPayment:
    amount: float
    method: str = "Unknown / Not specified"
    is_advance: bool = True
    is_full_payment: bool = False


class GeminiItemSchema(BaseModel):
    product: str
    quantity: float
    unit: Literal["kg", "pieces"] = "pieces"
    eggless: bool = False
    action: Literal["add", "replace"] = "add"

    @field_validator("quantity")
    @classmethod
    def check_positive_qty(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("quantity must be > 0")
        return v


class GeminiPaymentSchema(BaseModel):
    amount: Optional[float] = None
    method: str = "Unknown / Not specified"
    is_advance: bool = True
    is_full_payment: bool = False


class GeminiExtractionSchema(BaseModel):
    intent: Literal[
        "create_order",
        "modify_order",
        "cancel_order",
        "payment",
        "inquiry",
        "clarification_needed",
    ]
    items: List[GeminiItemSchema] = Field(default_factory=list)
    delivery_date: Optional[str] = None
    delivery_time: Optional[str] = None
    fulfillment_type: Literal["delivery", "pickup", "unspecified"] = "unspecified"
    address: Optional[str] = None
    payment: Optional[GeminiPaymentSchema] = None
    inquiry_topic: Optional[str] = None
    cancellation_reason: Optional[str] = None
    confidence: float = 0.85
    requires_confirmation: bool = False
    missing_fields: List[str] = Field(default_factory=list)
    explanation: str = ""

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        return max(0.0, min(1.0, float(v)))


@dataclass
class ExtractionResult:
    customer: str
    intent: str  # create_order | modify_order | cancel_order | payment | inquiry | clarification_needed
    items: List[ExtractedOrderItem] = field(default_factory=list)
    delivery_date: Optional[str] = None
    delivery_time: Optional[str] = None
    fulfillment_type: str = "unspecified"  # delivery | pickup | unspecified
    address: Optional[str] = None
    payment: Optional[ExtractedPayment] = None
    inquiry_topic: Optional[str] = None
    cancellation_reason: Optional[str] = None
    confidence: float = 0.85
    requires_confirmation: bool = False
    missing_fields: List[str] = field(default_factory=list)
    explanation: str = ""
    provider: str = "rule_fallback"

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "customer": self.customer,
            "intent": self.intent,
            "items": [
                {
                    "product": i.product,
                    "quantity": i.quantity,
                    "unit": i.unit,
                    "eggless": i.eggless,
                    "action": i.action,
                }
                for i in self.items
            ],
            "delivery_date": self.delivery_date,
            "delivery_time": self.delivery_time,
            "fulfillment_type": self.fulfillment_type,
            "address": self.address,
            "confidence": round(self.confidence, 2),
            "requires_confirmation": self.requires_confirmation,
            "missing_fields": self.missing_fields,
        }
        if self.payment:
            data["payment"] = {
                "amount": self.payment.amount,
                "method": self.payment.method,
                "is_advance": self.payment.is_advance,
                "is_full_payment": self.payment.is_full_payment,
            }
        if self.inquiry_topic:
            data["inquiry_topic"] = self.inquiry_topic
        if self.cancellation_reason:
            data["cancellation_reason"] = self.cancellation_reason
        return data


def _parse_word_or_num(raw: str) -> Optional[float]:
    s = raw.strip().lower()
    if s in WORD_NUMBERS:
        return WORD_NUMBERS[s]
    if s == "1/2":
        return 0.5
    m_mixed = re.match(r"^(\d+)\s+1/2$", s)
    if m_mixed:
        return float(m_mixed.group(1)) + 0.5
    try:
        return float(s)
    except ValueError:
        return None


def _resolve_date_from_text(text_lower: str, msg_date: date) -> Optional[str]:
    if re.search(r"\btoday\b|\btonight\b", text_lower):
        return msg_date.isoformat()
    if re.search(r"\btomorrow\b|\btmrw\b|\btommorow\b", text_lower):
        return (msg_date + timedelta(days=1)).isoformat()
    if re.search(r"\bday after tomorrow\b|\bday after tmrw\b", text_lower):
        return (msg_date + timedelta(days=2)).isoformat()

    # Explicit ISO date
    m_iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text_lower)
    if m_iso:
        return m_iso.group(1)

    # Explicit DD/MM or DD-MM
    m_dmy = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](20\d{2}|\d{2}))?\b", text_lower)
    if m_dmy:
        day_val = int(m_dmy.group(1))
        month_val = int(m_dmy.group(2))
        year_val = msg_date.year
        if m_dmy.group(3):
            y = int(m_dmy.group(3))
            year_val = y if y > 100 else 2000 + y
        try:
            return date(year_val, month_val, day_val).isoformat()
        except ValueError:
            pass

    # Weekday names (mon, fri, saturday, etc.)
    for name, target_wd in WEEKDAY_MAP.items():
        if re.search(rf"\b{name}\b", text_lower):
            days_ahead = (target_wd - msg_date.weekday()) % 7
            if days_ahead == 0:
                days_ahead = 0  # Same weekday explicitly referenced
            return (msg_date + timedelta(days=days_ahead)).isoformat()

    return None


def _resolve_time_from_text(text_lower: str) -> Optional[str]:
    # Explicit clock time e.g. "7pm", "7:30 pm", "19:00", "11 am"
    m_clock = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", text_lower)
    if m_clock:
        hr = int(m_clock.group(1))
        mn = int(m_clock.group(2) or 0)
        ampm = m_clock.group(3)
        if ampm == "pm" and hr < 12:
            hr += 12
        elif ampm == "am" and hr == 12:
            hr = 0
        if 0 <= hr <= 23 and 0 <= mn <= 59:
            return f"{hr:02d}:{mn:02d}"

    m_24 = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text_lower)
    if m_24:
        return f"{int(m_24.group(1)):02d}:{int(m_24.group(2)):02d}"

    if re.search(r"\bmorning\b", text_lower):
        return "10:00"
    if re.search(r"\bafternoon\b|\bnoon\b|\blunch\b", text_lower):
        return "14:00"
    if re.search(r"\bevening\b|\beve\b", text_lower):
        return "18:00"
    if re.search(r"\bnight\b", text_lower):
        return "20:00"
    return None


def _clean_address(raw_addr: str) -> Optional[str]:
    if not raw_addr:
        return None
    # Cut trailing clauses like "on fri", "tomorrow", "also 12 brownies", "please"
    cleaned = re.split(
        r"\b(?:on\s+(?:mon|tue|wed|thu|fri|sat|sun|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
        r"tomorrow|tmrw|today|also|and\s+\d+|pls|please|thanks)\b|[.,!]",
        raw_addr,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    if not cleaned or len(cleaned) < 2:
        return None
    # Preserve acronyms like HSR, BTM, KORMANGALA -> title case unless all-caps short acronym
    words = []
    for w in cleaned.split():
        if w.isupper() and len(w) <= 4:
            words.append(w)
        elif re.match(r"^\d+(?:st|nd|rd|th)$", w.lower()):
            words.append(w.lower())
        else:
            words.append(w.capitalize())
    return " ".join(words)


def _extract_fulfillment_and_address(text: str) -> tuple[str, Optional[str]]:
    text_lower = text.lower()
    if re.search(r"\bpick\s*up\b|\bpickup\b|\bcollect\b", text_lower):
        return "pickup", None

    if re.search(r"\bdeliver(?:y|ing)?\b", text_lower):
        # Match patterns like:
        # "deliver to HSR on fri", "delivery to Jayanagar 4th block", "Deliver Sat to Koramangala", "delivery JP Nagar"
        m_addr = re.search(
            r"\bdeliver(?:y|ing)?(?:\s+(?:on|by|for)?\s*(?:mon|tue|wed|thu|fri|sat|sun|monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|tmrw))?\s+(?:(?:to|at|in)\s+)?(.+)",
            text,
            flags=re.IGNORECASE,
        )
        addr = _clean_address(m_addr.group(1)) if m_addr else None
        if addr and addr.lower() in {"possible", "today", "tomorrow", "tmrw", "pls", "please"}:
            addr = None
        return "delivery", addr

    return "unspecified", None


def _extract_items_from_text(text: str) -> List[ExtractedOrderItem]:
    items: List[ExtractedOrderItem] = []
    # Split into smaller clauses by +, &, comma, "also", period while preserving context
    clauses = re.split(r"[+&.\n]|\balso\b|,", text, flags=re.IGNORECASE)
    qty_pattern = r"(one and a half|one and half|two and a half|two and half|a half|half|a dozen|dozen|one|two|three|four|five|six|\d+\s+1/2|1/2|\d+(?:\.\d+)?)"

    for clause in clauses:
        c = clause.strip()
        if not c:
            continue
        c_lower = c.lower()
        eggless_in_clause = bool(re.search(r"\begg\s*-?\s*less\b", c_lower))

        # Handle explicit "from X to Y" modification phrasing across any product
        m_from_to_cc = re.search(
            rf"cup\s*cakes?[^0-9]*from\s+\d+\s+to\s+(\d+)",
            c_lower,
        )
        if m_from_to_cc:
            items.append(
                ExtractedOrderItem(
                    product="Cupcake",
                    quantity=int(m_from_to_cc.group(1)),
                    unit="pieces",
                    action="replace",
                )
            )
            continue

        m_from_to_br = re.search(
            rf"brownies?[^0-9]*from\s+\d+\s+to\s+(\d+)",
            c_lower,
        )
        if m_from_to_br:
            items.append(
                ExtractedOrderItem(
                    product="Brownie",
                    quantity=int(m_from_to_br.group(1)),
                    unit="pieces",
                    action="replace",
                )
            )
            continue

        m_from_to_cj = re.search(
            rf"cookie\s*jars?[^0-9]*from\s+\d+\s+to\s+(\d+)",
            c_lower,
        )
        if m_from_to_cj:
            items.append(
                ExtractedOrderItem(
                    product="Cookie Jar",
                    quantity=int(m_from_to_cj.group(1)),
                    unit="pieces",
                    action="replace",
                )
            )
            continue

        # Chocolate Truffle Cake
        m_from_to_choc = re.search(
            rf"(?:choco(?:late)?\s+truffle(?:\s+cake)?|choco(?:late)?\s+cake)[^0-9]*from\s+{qty_pattern}\s*(?:kgs?)?\s+to\s+{qty_pattern}",
            c_lower,
        )
        if m_from_to_choc:
            q = _parse_word_or_num(m_from_to_choc.group(2))
            if q is not None:
                items.append(
                    ExtractedOrderItem(
                        product="Chocolate Truffle Cake",
                        quantity=q,
                        unit="kg",
                        eggless=eggless_in_clause,
                        action="replace",
                    )
                )
                continue

        # Red Velvet Cake
        m_from_to_rv = re.search(
            rf"red\s+velvet(?:\s+cake)?[^0-9]*from\s+{qty_pattern}\s*(?:kgs?)?\s+to\s+{qty_pattern}",
            c_lower,
        )
        if m_from_to_rv:
            q = _parse_word_or_num(m_from_to_rv.group(2))
            if q is not None:
                items.append(
                    ExtractedOrderItem(
                        product="Red Velvet Cake",
                        quantity=q,
                        unit="kg",
                        eggless=eggless_in_clause,
                        action="replace",
                    )
                )
                continue

        # Chocolate Truffle Cake
        m_choc = re.search(
            rf"{qty_pattern}\s*(?:kgs?|kilograms?)?\s*(?:of\s+)?(?:egg\s*-?\s*less\s+)?(?:choco(?:late)?\s+truffle(?:\s+cake)?|choco(?:late)?\s+cake|truffle\s+cake)",
            c_lower,
        )
        if m_choc:
            q = _parse_word_or_num(m_choc.group(1))
            if q is not None:
                items.append(
                    ExtractedOrderItem(
                        product="Chocolate Truffle Cake",
                        quantity=q,
                        unit="kg",
                        eggless=eggless_in_clause,
                    )
                )

        # Red Velvet Cake
        m_rv = re.search(
            rf"{qty_pattern}\s*(?:kgs?|kilograms?)?\s*(?:of\s+)?(?:egg\s*-?\s*less\s+)?red\s+velvet(?:\s+cake)?",
            c_lower,
        )
        if m_rv:
            q = _parse_word_or_num(m_rv.group(1))
            if q is not None:
                items.append(
                    ExtractedOrderItem(
                        product="Red Velvet Cake",
                        quantity=q,
                        unit="kg",
                        eggless=eggless_in_clause,
                    )
                )

        # Brownies
        m_br = re.search(rf"{qty_pattern}\s*(?:pcs|pieces|nos)?\s*brownies?", c_lower)
        if m_br:
            q = _parse_word_or_num(m_br.group(1))
            if q is not None:
                items.append(
                    ExtractedOrderItem(
                        product="Brownie",
                        quantity=int(q) if q.is_integer() else q,
                        unit="pieces",
                    )
                )

        # Cupcakes (handle "make the cupcakes 12 not 6" separately in modify logic, or normal "12 cupcakes")
        m_cc = re.search(rf"{qty_pattern}\s*(?:pcs|pieces|nos)?\s*cup\s*cakes?", c_lower)
        if m_cc:
            q = _parse_word_or_num(m_cc.group(1))
            if q is not None:
                items.append(
                    ExtractedOrderItem(
                        product="Cupcake",
                        quantity=int(q) if q.is_integer() else q,
                        unit="pieces",
                    )
                )
        else:
            # Handle "cupcakes 12" or "cupcakes to 12"
            m_cc_rev = re.search(r"cup\s*cakes?\s*(?:to|as|=)?\s*(\d+)", c_lower)
            if m_cc_rev:
                items.append(
                    ExtractedOrderItem(
                        product="Cupcake",
                        quantity=int(m_cc_rev.group(1)),
                        unit="pieces",
                    )
                )

        # Cookie Jars
        m_cj = re.search(rf"{qty_pattern}\s*(?:pcs|pieces|nos)?\s*cookie\s*jars?", c_lower)
        if m_cj:
            q = _parse_word_or_num(m_cj.group(1))
            if q is not None:
                items.append(
                    ExtractedOrderItem(
                        product="Cookie Jar",
                        quantity=int(q) if q.is_integer() else q,
                        unit="pieces",
                    )
                )

    return items


class DeterministicRuleExtractor:
    """Zero-dependency deterministic parser for informal WhatsApp bakery messages."""

    def extract(
        self,
        customer_name: str,
        text: str,
        message_timestamp: datetime,
    ) -> ExtractionResult:
        cleaned = text.strip()
        lower = cleaned.lower()

        # 1. Cancellation intent
        if re.search(r"\bcancel\b", lower):
            reason = None
            m_reason = re.search(r"(?:cancel[^,.]*[,.]\s*)(.+)", cleaned, flags=re.IGNORECASE)
            if m_reason:
                reason = m_reason.group(1).strip()
            elif "plans changed" in lower:
                reason = "Plans changed"
            return ExtractionResult(
                customer=customer_name,
                intent="cancel_order",
                cancellation_reason=reason or "Cancelled by customer",
                confidence=0.97,
                requires_confirmation=False,
                explanation=f"Detected explicit cancellation request from {customer_name}.",
                provider="rule_fallback",
            )

        # 2. Payment intent (never interpret a payment notification as a new order!)
        has_payment_cue = bool(
            re.search(r"\b(paid|pay|sent|transferred|advance|full amount|settled|gpay|google pay|upi|cash|bank transfer|neft|imps)\b", lower)
        )
        detected_items = _extract_items_from_text(cleaned)
        if has_payment_cue and not detected_items:
            is_full = bool(re.search(r"\bfull\s+amount\b|\bpaid\s+(?:in\s+)?full\b|\bfull\s+payment\b|\bsettled\b", lower))
            m_amt = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)", lower)
            amount = float(m_amt.group(1).replace(",", "")) if m_amt else 0.0

            # Never invent a payment method when omitted!
            method = "Unknown / Not specified"
            if "gpay" in lower or "google pay" in lower:
                method = "GPay"
            elif "cash" in lower:
                method = "Cash"
            elif "bank" in lower or "neft" in lower or "imps" in lower:
                method = "Bank Transfer"
            elif "upi" in lower or "phonepe" in lower or "paytm" in lower:
                method = "UPI"

            if amount > 0 or is_full:
                desc = (
                    f"Detected full-amount payment notification ({method}); resolving against customer's outstanding order balance."
                    if is_full and amount == 0
                    else f"Detected payment notification of ₹{amount:.2f} ({method}); linking to existing order instead of creating a new order."
                )
                return ExtractionResult(
                    customer=customer_name,
                    intent="payment",
                    payment=ExtractedPayment(
                        amount=amount,
                        method=method,
                        is_advance=("advance" in lower and not is_full),
                        is_full_payment=is_full,
                    ),
                    confidence=0.96,
                    requires_confirmation=False,
                    explanation=desc,
                    provider="rule_fallback",
                )

        # 3. Modification intent (e.g. "sorry make the cupcakes 12 not 6", "Can you make it 2 kg instead?")
        is_modification = bool(
            re.search(
                r"\b(not\s+\d+|instead(?:\s+of)?|make\s+(?:the|it)|change\s+(?:the|my|it)|update\s+(?:the|my|it)|modify)\b",
                lower,
            )
        )
        if is_modification:
            if not detected_items:
                # Handle context-dependent quantity modification e.g. "Can you make it 2 kg instead?"
                qty_pat = r"(one and a half|one and half|two and a half|two and half|a half|half|one|two|three|four|five|six|\d+(?:\.\d+)?)"
                m_it_kg = re.search(rf"{qty_pat}\s*(?:kgs?|kilograms?)\b", lower)
                if m_it_kg:
                    q_val = _parse_word_or_num(m_it_kg.group(1))
                    if q_val is not None:
                        detected_items = [
                            ExtractedOrderItem(
                                product="__EXISTING_CAKE__",
                                quantity=q_val,
                                unit="kg",
                                eggless=bool(re.search(r"\begg\s*-?\s*less\b", lower)),
                                action="replace",
                            )
                        ]
                else:
                    m_it_num = re.search(r"\b(?:make\s+it|change\s+it\s+to|to)\s+(\d+)\b", lower)
                    if m_it_num:
                        detected_items = [
                            ExtractedOrderItem(
                                product="__EXISTING_ITEM__",
                                quantity=int(m_it_num.group(1)),
                                unit="pieces",
                                action="replace",
                            )
                        ]

            if detected_items:
                for item in detected_items:
                    item.action = "replace"
                delivery_date = _resolve_date_from_text(lower, message_timestamp.date())
                delivery_time = _resolve_time_from_text(lower)
                fulfillment_type, address = _extract_fulfillment_and_address(cleaned)
                return ExtractionResult(
                    customer=customer_name,
                    intent="modify_order",
                    items=detected_items,
                    delivery_date=delivery_date,
                    delivery_time=delivery_time,
                    fulfillment_type=fulfillment_type,
                    address=address,
                    confidence=0.95,
                    requires_confirmation=False,
                    explanation="Detected order modification referencing existing order; updating active order rather than creating a duplicate.",
                    provider="rule_fallback",
                )

        # 4. Repeat / vague reference without history ("same as last time pls")
        if re.search(r"\bsame\s+as\s+last\s+time\b|\busual\b|\bsame\s+order\b|\brepeat\s+last\b", lower) and not detected_items:
            return ExtractionResult(
                customer=customer_name,
                intent="clarification_needed",
                confidence=0.92,
                requires_confirmation=True,
                missing_fields=["items", "fulfillment_date", "fulfillment_type"],
                explanation="Customer requested 'same as last time', but no prior order history exists to resolve items safely. Flagged for clarification.",
                provider="rule_fallback",
            )

        # 5. Inquiry without order items (e.g. "Do you do gluten free?")
        if "gluten" in lower and not detected_items:
            return ExtractionResult(
                customer=customer_name,
                intent="inquiry",
                inquiry_topic="gluten_free",
                confidence=0.96,
                requires_confirmation=False,
                explanation="Detected a gluten-free product inquiry with no order commitment; queued for Meera's reply without creating an order.",
                provider="rule_fallback",
            )

        if ("?" in cleaned or re.search(r"^(?:do you|can you|what|how much|price|menu|available)\b", lower)) and not detected_items:
            return ExtractionResult(
                customer=customer_name,
                intent="inquiry",
                inquiry_topic="general",
                confidence=0.90,
                requires_confirmation=False,
                explanation="Detected general customer inquiry without order items.",
                provider="rule_fallback",
            )

        # 6. Order creation
        if detected_items:
            delivery_date = _resolve_date_from_text(lower, message_timestamp.date())
            delivery_time = _resolve_time_from_text(lower)
            fulfillment_type, address = _extract_fulfillment_and_address(cleaned)

            missing: List[str] = []
            if not delivery_date:
                missing.append("fulfillment_date")
            if fulfillment_type == "unspecified":
                missing.append("fulfillment_type")
            if fulfillment_type == "delivery" and not address:
                missing.append("address")

            # Confidence adjusts if essential details are missing
            confidence = 0.96 if not missing else 0.78
            return ExtractionResult(
                customer=customer_name,
                intent="create_order",
                items=detected_items,
                delivery_date=delivery_date,
                delivery_time=delivery_time,
                fulfillment_type=fulfillment_type,
                address=address,
                confidence=confidence,
                requires_confirmation=bool(missing),
                missing_fields=missing,
                explanation=(
                    f"Extracted {len(detected_items)} item(s) for {customer_name}"
                    + (f" on {delivery_date}" if delivery_date else " (date missing)")
                    + (f" ({fulfillment_type})" if fulfillment_type != "unspecified" else "")
                    + "."
                ),
                provider="rule_fallback",
            )

        # 7. Fallback unclear message
        return ExtractionResult(
            customer=customer_name,
            intent="clarification_needed",
            confidence=0.45,
            requires_confirmation=True,
            missing_fields=["items", "intent"],
            explanation="Could not confidently extract product items or actionable intent; requires manual review.",
            provider="rule_fallback",
        )


class AIExtractorService:
    """
    Modular AI message extractor supporting official Google GenAI SDK (Gemini),
    OpenAI, and DeterministicRuleExtractor fallback.
    Never claims Gemini is active unless a real successful API call has completed.
    """

    SYSTEM_PROMPT = (
        "You are BakeFlow AI's order extraction engine for a solo home baker in Bengaluru. "
        "Extract structured JSON from a WhatsApp message. Allowed products ONLY: "
        "'Chocolate Truffle Cake' (kg, increments 0.5), 'Red Velvet Cake' (kg, increments 0.5), "
        "'Brownie' (pieces), 'Cupcake' (pieces), 'Cookie Jar' (pieces), or '__EXISTING_CAKE__' "
        "if a modification says 'make it 2 kg instead' without naming the cake. "
        "Allowed intents: create_order, modify_order, cancel_order, payment, inquiry, clarification_needed. "
        "Never invent missing customer history, addresses, prices, or payment methods "
        "(if payment method is omitted, set method='Unknown / Not specified'; if 'paid full amount', set is_full_payment=true). "
        "Never calculate prices, discounts, delivery fees, or capacity—business rules handle all calculations."
    )

    _last_verified_gemini: bool = False
    _last_status_reason: str = "Not tested yet"

    def __init__(self) -> None:
        self.settings = get_settings()
        self.fallback = DeterministicRuleExtractor()
        self._gemini_client = None
        if self.settings.gemini_api_key.strip() and genai is not None:
            try:
                opts = genai_types.HttpOptions(timeout=15000) if genai_types else None
                self._gemini_client = genai.Client(
                    api_key=self.settings.gemini_api_key.strip(),
                    http_options=opts,
                )
            except Exception as exc:
                logger.warning("Gemini client initialization failed: %s", exc)
                AIExtractorService._last_verified_gemini = False
                AIExtractorService._last_status_reason = f"Init failed: {exc}"

    @classmethod
    def get_runtime_status(cls) -> Dict[str, Any]:
        settings = get_settings()
        has_key = bool(settings.gemini_api_key.strip())
        if not has_key:
            return {
                "configured_provider": settings.ai_provider,
                "active_provider": "rule_fallback",
                "gemini_sdk_installed": genai is not None,
                "gemini_key_present": False,
                "gemini_verified": False,
                "gemini_model": settings.gemini_model,
                "status_reason": "GEMINI_API_KEY not configured; deterministic rule parser active.",
            }
        if cls._last_verified_gemini:
            return {
                "configured_provider": settings.ai_provider,
                "active_provider": "gemini",
                "gemini_sdk_installed": genai is not None,
                "gemini_key_present": True,
                "gemini_verified": True,
                "gemini_model": settings.gemini_model,
                "status_reason": "Verified live Gemini API response.",
            }
        return {
            "configured_provider": settings.ai_provider,
            "active_provider": "rule_fallback",
            "gemini_sdk_installed": genai is not None,
            "gemini_key_present": True,
            "gemini_verified": False,
            "gemini_model": settings.gemini_model,
            "status_reason": cls._last_status_reason or "Gemini configured; awaiting successful live API verification.",
        }

    def verify_gemini_live(self) -> Dict[str, Any]:
        """Run a lightweight real Gemini API request to verify live connectivity without exposing keys."""
        if not self.settings.gemini_api_key.strip() or self._gemini_client is None:
            AIExtractorService._last_verified_gemini = False
            AIExtractorService._last_status_reason = "GEMINI_API_KEY not configured; using deterministic fallback."
            return self.get_runtime_status()
        try:
            resp = self._gemini_client.models.generate_content(
                model=self.settings.gemini_model,
                contents='Respond with JSON: {"status":"ok"}',
                config=genai_types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                )
                if genai_types
                else None,
            )
            if resp and getattr(resp, "text", None):
                AIExtractorService._last_verified_gemini = True
                AIExtractorService._last_status_reason = "Live Gemini API probe succeeded."
        except Exception as exc:
            AIExtractorService._last_verified_gemini = False
            AIExtractorService._last_status_reason = f"Gemini probe failed ({type(exc).__name__}); using deterministic fallback."
        return self.get_runtime_status()

    def extract(
        self,
        customer_name: str,
        text: str,
        message_timestamp: datetime,
    ) -> ExtractionResult:
        provider = self.settings.effective_ai_provider
        if provider == "gemini" and self._gemini_client is not None:
            try:
                res = self._call_gemini(customer_name, text, message_timestamp)
                AIExtractorService._last_verified_gemini = True
                AIExtractorService._last_status_reason = "Live Gemini extraction succeeded."
                return res
            except Exception as exc:
                AIExtractorService._last_verified_gemini = False
                AIExtractorService._last_status_reason = f"Gemini call failed ({type(exc).__name__}); fallback used."
                logger.warning("Gemini extraction failed (%s); falling back to rule parser.", type(exc).__name__)
        elif provider == "openai":
            try:
                return self._call_openai(customer_name, text, message_timestamp)
            except Exception as exc:
                logger.warning("OpenAI extraction failed (%s); falling back to rule parser.", type(exc).__name__)

        return self.fallback.extract(customer_name, text, message_timestamp)

    def generate_reply_with_llm(self, prompt: str) -> Optional[str]:
        """Optional Gemini reply drafting when Gemini is configured & verified; returns None on fallback."""
        if self.settings.effective_ai_provider != "gemini" or self._gemini_client is None:
            return None
        try:
            resp = self._gemini_client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=genai_types.GenerateContentConfig(temperature=0.3) if genai_types else None,
            )
            text = (getattr(resp, "text", None) or "").strip()
            if text:
                AIExtractorService._last_verified_gemini = True
                return text
        except Exception as exc:
            logger.warning("Gemini reply generation failed (%s); using deterministic template.", type(exc).__name__)
        return None

    def _build_user_prompt(self, customer_name: str, text: str, ts: datetime) -> str:
        return (
            f"Message Timestamp (Asia/Kolkata): {ts.strftime('%Y-%m-%d %H:%M')} ({ts.strftime('%A')})\n"
            f"Customer Name: {customer_name}\n"
            f"Message: {text}"
        )

    def _parse_validated_schema(
        self,
        validated: GeminiExtractionSchema,
        customer_name: str,
        provider_name: str,
    ) -> ExtractionResult:
        items = [
            ExtractedOrderItem(
                product=i.product,
                quantity=float(i.quantity),
                unit=i.unit,
                eggless=i.eggless,
                action=i.action,
            )
            for i in validated.items
        ]
        payment = (
            ExtractedPayment(
                amount=float(validated.payment.amount or 0.0),
                method=validated.payment.method or "Unknown / Not specified",
                is_advance=validated.payment.is_advance,
                is_full_payment=validated.payment.is_full_payment,
            )
            if validated.payment and (validated.payment.amount or validated.payment.is_full_payment)
            else None
        )
        normalized_time = validated.delivery_time
        if normalized_time:
            resolved_t = _resolve_time_from_text(normalized_time.lower())
            if resolved_t:
                normalized_time = resolved_t

        return ExtractionResult(
            customer=customer_name,
            intent=validated.intent,
            items=items,
            delivery_date=validated.delivery_date,
            delivery_time=normalized_time,
            fulfillment_type=validated.fulfillment_type,
            address=validated.address,
            payment=payment,
            inquiry_topic=validated.inquiry_topic,
            cancellation_reason=validated.cancellation_reason,
            confidence=float(validated.confidence),
            requires_confirmation=validated.requires_confirmation,
            missing_fields=list(validated.missing_fields),
            explanation=validated.explanation or f"Extracted via {provider_name} with Pydantic validation.",
            provider=provider_name,
        )

    def _call_gemini(self, customer_name: str, text: str, ts: datetime) -> ExtractionResult:
        assert self._gemini_client is not None
        config = (
            genai_types.GenerateContentConfig(
                system_instruction=self.SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=GeminiExtractionSchema,
                temperature=0.1,
            )
            if genai_types
            else None
        )
        resp = self._gemini_client.models.generate_content(
            model=self.settings.gemini_model,
            contents=self._build_user_prompt(customer_name, text, ts),
            config=config,
        )
        raw_json = getattr(resp, "text", None) or ""
        validated = GeminiExtractionSchema.model_validate_json(raw_json)
        return self._parse_validated_schema(validated, customer_name, "gemini")

    def _call_openai(self, customer_name: str, text: str, ts: datetime) -> ExtractionResult:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        body = {
            "model": self.settings.openai_model,
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": self._build_user_prompt(customer_name, text, ts)},
            ],
        }
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        raw_json = data["choices"][0]["message"]["content"]
        validated = GeminiExtractionSchema.model_validate_json(raw_json)
        return self._parse_validated_schema(validated, customer_name, "openai")
