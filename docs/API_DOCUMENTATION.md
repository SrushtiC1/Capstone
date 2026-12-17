# BakeFlow AI – REST API Documentation

Base URL: `http://127.0.0.1:8000` (interactive Swagger UI at `/docs`)

## Endpoints

### Health & Dashboard
- `GET /api/health` — Database connectivity check, active AI provider, and business date.
- `GET /api/dashboard?start_date=&end_date=` — Executive KPIs, revenue chart, status counts, baking schedule, pending replies, and recent messages.

### Daily Operations Engine (Re-runnable Evening Workflow)
- `GET /api/operations` — Last processing run, persistent run history, lifetime totals, updated baking schedule, and billing summary.
- `POST /api/operations/run` — Process a batch of WhatsApp messages (raw text or structured JSON) chronologically & idempotently and persist a `DailyOperationRun` record.
- `POST /api/operations/upload` — Upload a `.txt` transcript or `.json` message file and process it through the idempotent pipeline.
- `POST /api/operations/reprocess` — Safely reprocess all stored messages idempotently without creating duplicate orders or payments.
- `POST /api/operations/refresh-plan` — Recalculate all active orders, bills, dues, capacity warnings, and regenerate the multi-day baking schedule snapshot.

### WhatsApp Messages
- `GET /api/messages?status=&customer=` — List messages with extracted JSON, confidence, and AI explanation.
- `POST /api/messages/process` — Process a structured batch of messages chronologically and idempotently.
- `POST /api/messages/import` — Parse raw pasted WhatsApp transcript text and run the 12-step pipeline.
- `POST /api/messages/{id}/resolve` — Manually resolve an uncertain/clarification message and commit an order.

### Orders
- `GET /api/orders?status=&customer=&fulfillment_date=` — Filterable list of orders with full bill breakdown, items, payments, and events.
- `GET /api/orders/{id}` — Full order detail.
- `GET /api/orders/{id}/messages` — Original WhatsApp messages linked to the order.
- `POST /api/orders` — Create a new order manually with business rule validation.
- `PUT /api/orders/{id}` — Update items, fulfillment date/time, mode, address, or status (recalculates bill and capacity).
- `POST /api/orders/{id}/cancel` — Cancel an order (sets revenue contribution and cake capacity to 0).

### Billing & Payments
- `GET /api/billing/summary?start_date=&end_date=` — Confirmed revenue, provisional order value, advances, outstanding dues, discounts, and product breakdown.
- `GET /api/billing/dues` — Customer-wise outstanding balances and order breakdowns.
- `GET /api/payments` — Full payment history across all customers.
- `POST /api/payments` — Record a full or partial payment (`GPay`, `UPI`, `Cash`, `Bank Transfer`) with overpayment protection.

### Baking Planner
- `GET /api/baking-plan?target_date=2026-12-16&days=4` — Daily cake capacity (4 kg cap), confirmed vs provisional breakdown, brownies/cupcakes/cookie jars, and delivery/pickup lists.

### Customers
- `GET /api/customers` — Customer list with repeat-discount status, spending, paid, and dues.
- `GET /api/customers/{id}` — Customer profile with orders and payments.
- `POST /api/customers` — Create customer.
- `PUT /api/customers/{id}` — Update customer phone, address, repeat status, or notes.

### AI Reply Queue
- `GET /api/replies?status=pending|replied|all` — List generated WhatsApp reply drafts.
- `PUT /api/replies/{id}` — Save edited reply draft text.
- `POST /api/replies/{id}/mark-replied` — Mark draft as replied.

### Settings
- `GET /api/settings` — AI provider config, product catalog, and business rules.
- `PUT /api/settings/rules/{key}` — Update a business rule threshold.
- `POST /api/settings/reset-demo-data` — Reset transactional tables and re-seed the initial 12 challenge messages.
