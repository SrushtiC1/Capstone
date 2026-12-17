# BakeFlow AI – System Architecture

## Architectural Layers

```
┌──────────────────────────────────────────────────────────┐
│                 Next.js 15 Frontend (React 19)           │
│  Overview • Inbox • Orders • Billing • Planner • Replies │
└────────────────────────────┬─────────────────────────────┘
                             │ REST JSON (HTTP)
┌────────────────────────────▼─────────────────────────────┐
│                   FastAPI API Layer                      │
│   Pydantic v2 Validation • Routers • Exception Handlers  │
└────────────────────────────┬─────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        ▼                    ▼                    ▼
┌──────────────┐   ┌──────────────────┐   ┌───────────────┐
│ AI Extractor │   │ MessageProcessor │   │ Order & Bill  │
│  (Gemini /   │──▶│ (12-Step Pipeline│◀─▶│ Rule Engine   │
│ OpenAI / Rule│   │  & Idempotency)  │   │  (Decimal)    │
└──────────────┘   └────────┬─────────┘   └───────┬───────┘
                            │                     │
                            ▼                     ▼
                   ┌──────────────────────────────────────┐
                   │   SQLAlchemy 2.0 ORM (SQLite / PG)   │
                   │  Customers • Orders • Items • Msgs   │
                   │  Payments • Replies • Events • Rules │
                   └──────────────────────────────────────┘
```

## Key Engineering Decisions

1. **Strict Separation of Concerns**
   - `business_rules.py` is pure, stateless domain logic using Python `Decimal` (`ROUND_HALF_UP`) so financial calculations never suffer floating-point drift.
   - `ai_extractor.py` decouples LLM integration from business state. Regardless of whether Gemini, OpenAI, or the deterministic fallback extracts the JSON, every output passes through `business_rules.py` before touching the database.
   - UI components contain zero business rule calculations; all totals, discounts, fees, and capacity metrics come directly from backend APIs.

2. **Idempotency & Duplicate Handling**
   - Each `WhatsAppMessage` has a unique `external_message_id` preventing double-processing on retries or re-imports.
   - Identical content from the same customer (`content_fingerprint`) is automatically flagged `duplicate_merged` and linked to the existing order without creating duplicate orders or bills.
   - `Payment.idempotency_key` ensures repeated payment messages (e.g., *"Paid 1000 advance on GPay"*) never double-credit an order.

3. **Provisional vs Confirmed Accounting**
   - Orders requiring 24-hour notice time confirmation (`Pending Confirmation`) are kept separate from `Confirmed` revenue in summaries and from committed baking production in the Baking Planner, while still displaying total active demand transparently.

4. **Database Portability**
   - Standard SQLAlchemy 2.0 column types (`Numeric(10, 2)`, `Date`, `DateTime`, `ForeignKey`) ensure seamless migration from SQLite (`sqlite:///./bakeflow.db`) to PostgreSQL (`postgresql+psycopg2://...`) via `DATABASE_URL`.
