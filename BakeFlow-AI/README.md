# BakeFlow AI – Solopreneur Operating System

**BakeFlow AI** is an AI-powered operations operating system built for **Meera**, a solo home baker in Bengaluru. It converts casual, unstructured WhatsApp customer messages into validated orders, `Decimal`-accurate bills, timezone-aware 24-hour advance-notice checks, 4 kg/day cake capacity schedules, payment ledgers, and editable WhatsApp reply drafts.

---

## Business Problem

Solo home bakers receive orders, modifications, cancellations, advance payments, and product inquiries via informal WhatsApp threads. Manually tracking quantities, eggless surcharges, repeat-customer discounts, delivery thresholds, advance payments, and daily oven limits is error-prone and time-consuming.

BakeFlow AI turns daily WhatsApp conversations into a deterministic, auditable plan:

```text
WhatsApp Messages → Gemini / Rule AI Extraction → Deterministic Business Rule Validation
→ Order & Payment Ledger → Baking Planner (4 kg/day cap) → Editable Customer Reply Queue
```

---

## Features Implemented

### 1. Gemini AI Integration + Deterministic Rule-Based Fallback
- **Official Google GenAI SDK (`google-genai`)**: Uses `gemini-3.5-flash-lite` with Pydantic-validated structured JSON output (`GeminiExtractionSchema`) for intent classification, product/quantity/variant extraction, modifications, cancellations, payment detection, and customer inquiries.
- **Deterministic Fallback (`DeterministicRuleExtractor`)**: Automatically activates if `GEMINI_API_KEY` is missing, invalid, or an API call fails/times out (15s timeout), ensuring the app never breaks without credentials.
- **Honest Runtime Status**: Reports `gemini` only after a live `generateContent` verification request succeeds; otherwise reports `rule_fallback`.
- **Strict Separation**: The LLM never calculates prices, discounts, delivery fees, 24-hour notice checks, or oven capacity—all financial and operational rules live in `backend/app/services/business_rules.py`.

### 2. Re-Runnable Daily Operations & WhatsApp Message Processing
- **12-Step Pipeline**: Handles new orders, order modifications (including context-only updates like `"Can you make it 2 kg instead?"`), cancellations, advance/full payments (`"Paid full amount"` without inventing payment methods), duplicate message merging, and uncertain clarifications (`"Same as last time pls"`).
- **Multi-Layer Idempotency**: Deduplicates by `external_message_id`, exact `(content_fingerprint, message_timestamp)`, and `content_fingerprint` so re-importing the same messages never creates duplicate orders or payments.
- **Daily Operations Page (`/operations`)**: Paste raw WhatsApp transcripts (with or without timestamps), upload `.txt`/`.json` files, run **Reprocess Messages** or **Refresh Business Plan**, and inspect persistent `DailyOperationRun` audit summaries.
- **Editable Manual Review (`/inbox`)**: Review and commit uncertain messages before creating orders.

### 3. Order Management (`/orders`)
- Full order table with Order ID, Customer, Products, Quantity, Order Date, Fulfillment Date/Time, Mode/Location, Item Total, Discount, Delivery Fee, Final Bill, Paid, Outstanding Due, Payment Status, and Order Status.
- Inline status updates, order editor, cancellation (automatically excludes cancelled revenue and cake load), original WhatsApp message provenance, and `OrderEvent` audit trail.
- Inline **Enter Time (24h check)** modal for `Pending Confirmation` orders using timezone-aware `Asia/Kolkata` arithmetic (`Requested Fulfillment Datetime - Original Message Datetime >= 24 hours`).

### 4. Billing & Payment Tracking (`/billing`)
- Uses Python `Decimal` (`ROUND_HALF_UP`) arithmetic:
  - Chocolate Truffle Cake: ₹800/kg | Red Velvet Cake: ₹950/kg | Eggless surcharge: +₹100/kg (0.5 kg increments only)
  - Brownie: ₹60 | Cookie Jar: ₹350 | Cupcake: ₹50 each or ₹270 per box of 6 (automatically optimized)
  - 10% repeat-customer discount (Anjali, Farhan, Kavya) applied before delivery calculation
  - Delivery ₹80 (free if discounted item subtotal ≥ ₹1,500; pickup always free)
- Supports partial payments (`GPay`, `UPI`, `Cash`, `Bank Transfer`, `Unknown / Not specified`) with overpayment protection.
- Separates **Confirmed Order Value** from **Provisional Order Value** (time-confirmation pending).

### 5. Baking Planner (`/baking-planner`)
- Multi-day production schedule separating **Confirmed Production** vs **Provisional Demand**.
- Tracks the **4 kg/day cake limit** (excluding brownies, cupcakes, and cookie jars) and displays **HIGH PRIORITY OVER-CAPACITY WARNINGS** with excess kg and utilization % without silently altering customer orders.

### 6. Customer Database (`/customers`) & Reply Queue (`/assistant`)
- Tracks repeat-discount eligibility, spending, dues, and order/payment history without inventing missing phone numbers or addresses.
- Generates editable WhatsApp reply drafts (Copy + Mark as Replied; never auto-sends, and never claims unconfirmed gluten-free availability).

---

## Technology Stack

- **Frontend**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide React, Recharts.
- **Backend**: Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2.0 ORM, `google-genai`, `tzdata` (`Asia/Kolkata`).
- **Database**: SQLite (`bakeflow.db` local default; PostgreSQL-compatible via `DATABASE_URL`).
- **Testing**: `pytest` unit and integration suite (`19` tests).

---

## System Architecture

```text
BakeFlow-AI/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, lifespan init & Gemini probe
│   │   ├── config.py            # Environment settings (.env)
│   │   ├── database.py          # SQLAlchemy engine & session management
│   │   ├── models.py            # Customer, Order, OrderItem, WhatsAppMessage, Payment, ReplyDraft, OrderEvent, DailyOperationRun
│   │   ├── schemas.py           # Pydantic v2 request/response schemas
│   │   ├── routers/             # REST endpoints (/api/dashboard, /operations, /messages, /orders, /billing, /baking-plan, /customers, /replies, /settings, /health)
│   │   └── services/            # business_rules.py, ai_extractor.py, message_processor.py, operations_service.py, order_service.py, reply_generator.py, analytics_service.py, seed_service.py
│   ├── scripts/init_db.py       # Standalone DB initialization & seeding script
│   ├── tests/                   # Unit & integration tests (19 tests)
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/app/                 # 9 App Router pages (/, /operations, /inbox, /orders, /billing, /baking-planner, /customers, /assistant, /settings)
│   ├── src/components/          # AppShell, Recharts charts, reusable UI primitives
│   ├── src/lib/                 # Typed API client, TypeScript interfaces, INR/date formatters
│   ├── .env.example
│   └── package.json
├── documentation/
│   ├── ARCHITECTURE.md
│   ├── API_DOCUMENTATION.md
│   ├── SAMPLE_DATASET.json
│   └── TEST_REPORT.md
├── .gitignore
└── README.md
```

---

## Installation & Running Locally

### 1. Backend Setup (FastAPI)

```bash
cd BakeFlow-AI/backend
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env`:
- Set `AI_PROVIDER=gemini` and add your `GEMINI_API_KEY` (leave blank to run with the deterministic rule-based fallback).
- Default `GEMINI_MODEL=gemini-3.5-flash-lite`.
- Default `DATABASE_URL=sqlite:///./bakeflow.db` (switch to a PostgreSQL connection string for Postgres).

Start the backend:
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Swagger API documentation is available at `http://127.0.0.1:8000/docs`.

### 2. Frontend Setup (Next.js 15)

```bash
cd BakeFlow-AI/frontend
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`.

---

## Testing Instructions

Run the complete backend unit and integration test suite:

```bash
cd BakeFlow-AI/backend
.\.venv\Scripts\python.exe -m pytest -v
```

Verify the frontend TypeScript & production build:

```bash
cd BakeFlow-AI/frontend
npm run build
```

See [documentation/TEST_REPORT.md](./documentation/TEST_REPORT.md) and [documentation/API_DOCUMENTATION.md](./documentation/API_DOCUMENTATION.md) for detailed test coverage and endpoint specifications.
