# BakeFlow AI – Test & Verification Report (Update 3)

## 1. Automated Backend Tests (`pytest`)

Command:
```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Results: **19 passed, 0 failed** (run in 4.18s)

### Test Suites
- `tests/test_business_rules.py` (8 tests): Product pricing, eggless surcharge, cupcake box optimization, repeat customer discount, delivery threshold, free pickup, 0.5 kg cake increment validation, 24-hour notice validation, 4 kg capacity rule, overpayment prevention.
- `tests/test_integration_challenge.py` (5 tests): Initial 12-message dataset totals (`₹6,178.00` active, `₹1,000.00` advance, `₹5,178.00` due), 3.5 kg Thursday / 0.5 kg Friday / 0 kg Saturday, manual resolution, and cancellation recalculation.
- `tests/test_daily_operations.py` (2 tests): Re-runnable daily operations (Runs 1, 2, 3), idempotent `/api/operations/reprocess`, `/api/operations/refresh-plan`, and `/api/operations/upload`.
- `tests/test_update3.py` (4 tests):
  - `test_gemini_sdk_structured_extraction_and_fallback`: Verified official `google-genai` SDK + Pydantic `GeminiExtractionSchema` validation and automatic fallback to `DeterministicRuleExtractor` on failure or missing key.
  - `test_api_key_never_exposed_in_responses`: Verified `/api/health`, `/api/settings`, and `/api/dashboard` never expose API keys.
  - `test_exact_24_hour_ist_notice_validation`: Verified timezone-aware `Asia/Kolkata` 24-hour boundary (`24h` valid, `23h59m` invalid, missing time `Pending Confirmation`).
  - `test_update3_full_pipeline_runs_1_2_3_4_and_all_four_outputs`: Verified Runs 1 → 2 → 3 → 4 and exact Update 3 outputs:
    - Total active/provisional order value = **₹7,533.00** (Confirmed: **₹2,665.00**, Provisional: **₹4,868.00**)
    - Total paid = **₹2,145.00** (Rohit ₹1,145.00 `Unknown / Not specified` + Kavya ₹1,000.00 `GPay`)
    - Total outstanding = **₹5,388.00**
    - Thursday 17 Dec cake demand = **5.00 kg** (3 kg Chocolate Truffle + 2 kg Red Velvet), **+1.00 kg** over-capacity warning (`125.0%`), 12 brownies
    - Friday 18 Dec = **0.50 kg** Red Velvet Eggless, 12 cupcakes
    - Saturday 19 Dec = **0.00 kg** cakes, 3 cookie jars, 10 cupcakes
    - All 9 customer reply drafts generated and Run 4 duplicate replay yielded `0` duplicates.

## 2. Live Database & API Verification

Executed Update 3 (`RUN-0002`) and Run 4 (`RUN-0003`) directly against live SQLite `bakeflow.db` via FastAPI (`http://127.0.0.1:8000`) preserving all historical records and timestamps.

## 3. Frontend Build Verification (`next build`)

Verified TypeScript compilation, ESLint checks, and static/dynamic App Router generation across all 9 pages (`/`, `/operations`, `/inbox`, `/orders`, `/billing`, `/baking-planner`, `/customers`, `/assistant`, `/settings`).
