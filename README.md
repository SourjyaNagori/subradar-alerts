# SubRadar Alerts

Recurring OTT plans, broadband bills, and UPI AutoPay mandates are easy to forget until the renewal debit hits your account. **SubRadar Alerts** tracks all recurring subscriptions in one dashboard, normalizes monthly and yearly spend, and sends automatic **10-day advance warnings** (plus an optional 2-day final nudge) over **Email**, **Telegram**, or both.

- **Live Demo:** https://subradar-alerts.onrender.com
- **Interactive API Docs:** `/docs` (FastAPI Swagger UI)

![SubRadar Alerts Dashboard](docs/dashboard-preview.png)

---

## What It Does

- **Unified Spend Overview:** Converts monthly, quarterly, and yearly plans into a single monthly burn rate and annual projection.
- **10-Day Advance Radar:** Highlights upcoming renewals due within 10 days and dispatches reminders automatically.
- **User-Controlled Alert Channels:** Toggle Email and Telegram independently from the dashboard settings tab, customize lead days (1–30 days), and verify delivery with one-click test buttons.
- **Duplicate-Safe Delivery Logs:** Every dispatched alert is recorded in `alert_logs` against a composite unique constraint so retries never double-alert for the same billing cycle.
- **One-Click Renewal Rollover:** Advance a plan's renewal date cleanly across month-end edge cases (e.g., Jan 31 to Feb 28).
- **Zero-Friction Local Mode:** Automatically creates a local SQLite database with pre-seeded sample plans when `DATABASE_URL` is blank, and runs email/Telegram senders in terminal dry-run mode until you add real credentials.

---

## Run Locally (Option 1 — Native Python, under 1 minute)

Requires Python 3.11+. No external database setup needed.

```bash
git clone [https://github.com/SourjyaNagori/subradar-alerts.git](https://github.com/SourjyaNagori/subradar-alerts.git)
cd subradar-alerts

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 7001
```

Open `http://127.0.0.1:7001` for the dashboard or `http://127.0.0.1:7001/docs` for the REST API.

## Run Locally (Option 2 — Docker Compose)

```bash
git clone [https://github.com/SourjyaNagori/subradar-alerts.git](https://github.com/SourjyaNagori/subradar-alerts.git)
cd subradar-alerts
cp .env.example .env
docker compose up --build
```

App will be available at `http://127.0.0.1:7001` with persistent SQLite storage in a Docker volume.

---

## Core API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check and active DB engine (`sqlite` or `postgresql`) |
| `GET` | `/api/subscriptions` | List subscriptions with monthly normalization and due-soon KPIs |
| `POST` | `/api/subscriptions` | Add a new recurring plan |
| `POST` | `/api/subscriptions/{id}/renew` | Advance `next_renewal_date` by one billing cycle |
| `DELETE` | `/api/subscriptions/{id}` | Remove a subscription |
| `GET` / `PUT` | `/api/settings` | Read or update Email/Telegram opt-in toggles and reminder windows |
| `POST` | `/api/settings/test-alert` | Send an immediate test alert to verify a channel |
| `GET` | `/api/alert-logs` | Inspect recent alert delivery history |
| `POST` | `/api/reminders/dispatch-now` | Trigger a manual reminder check from the dashboard |
| `POST` | `/api/cron/dispatch` | Secret-protected (`X-Cron-Secret`) endpoint for daily automated scheduling |

---

## Running Tests

```bash
pytest -v
```

Tests run against isolated temporary SQLite databases and cover 10-day/2-day reminder matching, duplicate suppression, month-end date rollover, settings updates, and cron authorization.

---

## Further Documentation

- [Architecture & Engineering Trade-offs](docs/ARCHITECTURE.md)
- [Configuring Live Email & Telegram Alerts](docs/SETUP_ALERTS.md)
