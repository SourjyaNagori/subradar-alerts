from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
import secrets
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.config import get_settings
from app.database import get_db, get_db_engine_name, init_db, seed_demo_data
from app.services.dispatcher import dispatch_due_reminders, send_test_notification
from app.services.reminder_engine import (
    advance_renewal_date,
    find_due_reminders,
    normalize_monthly_amount,
)

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    seed_demo_data()
    yield


app = FastAPI(
    title="SubRadar Alerts",
    description="Track OTT & recurring subscriptions and receive 10-day advance alerts via Email or Telegram.",
    version="0.2.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


class SubscriptionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field("OTT", max_length=40)
    amount: float = Field(..., gt=0)
    currency: str = Field("INR", max_length=10)
    billing_cycle: Literal["monthly", "quarterly", "yearly"] = "monthly"
    next_renewal_date: date
    payment_method: str = Field("UPI AutoPay", max_length=60)
    notes: str = ""


class AlertSettingsUpdate(BaseModel):
    email_enabled: bool = True
    alert_email: str = ""
    telegram_enabled: bool = False
    telegram_chat_id: str = ""
    lead_days: int = Field(10, ge=1, le=30)
    final_nudge_days: int = Field(2, ge=0, le=15)


class TestAlertRequest(BaseModel):
    channel: Literal["email", "telegram"]
    destination: str = ""


def _get_demo_user_id() -> int:
    with get_db() as db:
        row = db.fetchone("SELECT id FROM users WHERE email = ?", ("demo@subradar.app",))
        if not row:
            return seed_demo_data()
        return int(row["id"])


@app.get("/", response_class=HTMLResponse)
def dashboard_page(request: Request):
    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "db_engine": get_db_engine_name(),
            "email_live": bool(settings.brevo_api_key or settings.smtp_host),
            "telegram_live": bool(settings.telegram_bot_token),
        },
    )


@app.get("/health")
def health_check():
    return {"status": "ok", "database_engine": get_db_engine_name()}


@app.get("/api/subscriptions")
def list_subscriptions():
    user_id = _get_demo_user_id()
    today = date.today()
    with get_db() as db:
        rows = db.fetchall(
            """
            SELECT * FROM subscriptions
            WHERE user_id = ?
            ORDER BY next_renewal_date ASC
            """,
            (user_id,),
        )

    items = []
    monthly_total = 0.0
    due_within_10_days = 0

    for r in rows:
        renew_dt = date.fromisoformat(str(r["next_renewal_date"])[:10])
        days_left = (renew_dt - today).days
        monthly_cost = normalize_monthly_amount(float(r["amount"]), r["billing_cycle"])
        if r["status"] == "active":
            monthly_total += monthly_cost
            if 0 <= days_left <= 10:
                due_within_10_days += 1

        items.append(
            {
                **r,
                "amount": float(r["amount"]),
                "next_renewal_date": renew_dt.isoformat(),
                "monthly_normalized": monthly_cost,
                "days_until_renewal": days_left,
            }
        )

    return {
        "summary": {
            "active_count": sum(1 for i in items if i["status"] == "active"),
            "monthly_burn": round(monthly_total, 2),
            "yearly_projection": round(monthly_total * 12, 2),
            "due_within_10_days": due_within_10_days,
        },
        "items": items,
    }


@app.post("/api/subscriptions", status_code=201)
def create_subscription(payload: SubscriptionCreate):
    user_id = _get_demo_user_id()
    with get_db() as db:
        row = db.fetchone(
            """
            INSERT INTO subscriptions (
                user_id, name, category, amount, currency,
                billing_cycle, next_renewal_date, payment_method, status, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
            RETURNING *
            """,
            (
                user_id,
                payload.name.strip(),
                payload.category.strip(),
                payload.amount,
                payload.currency.strip().upper(),
                payload.billing_cycle,
                payload.next_renewal_date.isoformat(),
                payload.payment_method.strip(),
                payload.notes.strip(),
            ),
        )
    return row


@app.post("/api/subscriptions/{sub_id}/renew")
def mark_subscription_renewed(sub_id: int):
    user_id = _get_demo_user_id()
    with get_db() as db:
        sub = db.fetchone(
            "SELECT * FROM subscriptions WHERE id = ? AND user_id = ?",
            (sub_id, user_id),
        )
        if not sub:
            raise HTTPException(status_code=404, detail="Subscription not found")

        current_dt = date.fromisoformat(str(sub["next_renewal_date"])[:10])
        new_dt = advance_renewal_date(current_dt, sub["billing_cycle"])
        db.execute(
            "UPDATE subscriptions SET next_renewal_date = ? WHERE id = ?",
            (new_dt.isoformat(), sub_id),
        )
    return {
        "id": sub_id,
        "previous_renewal_date": current_dt.isoformat(),
        "next_renewal_date": new_dt.isoformat(),
    }


@app.delete("/api/subscriptions/{sub_id}")
def delete_subscription(sub_id: int):
    user_id = _get_demo_user_id()
    with get_db() as db:
        existing = db.fetchone(
            "SELECT id FROM subscriptions WHERE id = ? AND user_id = ?",
            (sub_id, user_id),
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Subscription not found")
        db.execute("DELETE FROM subscriptions WHERE id = ?", (sub_id,))
    return {"deleted": True, "id": sub_id}


@app.get("/api/settings")
def get_alert_settings():
    user_id = _get_demo_user_id()
    with get_db() as db:
        row = db.fetchone("SELECT * FROM alert_settings WHERE user_id = ?", (user_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Settings not found")
        return {
            "email_enabled": bool(row["email_enabled"]),
            "alert_email": row["alert_email"] or "",
            "telegram_enabled": bool(row["telegram_enabled"]),
            "telegram_chat_id": row["telegram_chat_id"] or "",
            "lead_days": int(row["lead_days"]),
            "final_nudge_days": int(row["final_nudge_days"]),
        }


@app.put("/api/settings")
def update_alert_settings(payload: AlertSettingsUpdate):
    user_id = _get_demo_user_id()
    with get_db() as db:
        db.execute(
            """
            UPDATE alert_settings
            SET email_enabled = ?,
                alert_email = ?,
                telegram_enabled = ?,
                telegram_chat_id = ?,
                lead_days = ?,
                final_nudge_days = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (
                payload.email_enabled,
                payload.alert_email.strip(),
                payload.telegram_enabled,
                payload.telegram_chat_id.strip(),
                payload.lead_days,
                payload.final_nudge_days,
                user_id,
            ),
        )
    return {"saved": True, **payload.model_dump()}


@app.post("/api/settings/test-alert")
def trigger_test_alert(payload: TestAlertRequest):
    user_id = _get_demo_user_id()
    destination = payload.destination.strip()

    if not destination:
        with get_db() as db:
            row = db.fetchone("SELECT * FROM alert_settings WHERE user_id = ?", (user_id,))
            if row:
                destination = (
                    str(row["alert_email"] or "").strip()
                    if payload.channel == "email"
                    else str(row["telegram_chat_id"] or "").strip()
                )

    if not destination:
        raise HTTPException(
            status_code=400,
            detail=f"Enter a valid {payload.channel} destination before sending a test alert.",
        )

    outcome = send_test_notification(payload.channel, destination)
    if not outcome["ok"]:
        raise HTTPException(status_code=502, detail=outcome["detail"])
    return outcome


@app.get("/api/alert-logs")
def list_alert_logs():
    user_id = _get_demo_user_id()
    with get_db() as db:
        rows = db.fetchall(
            """
            SELECT
                l.id,
                s.name AS subscription_name,
                l.renewal_date_target,
                l.channel,
                l.lead_days_matched,
                l.status,
                l.error_message,
                l.sent_at
            FROM alert_logs l
            JOIN subscriptions s ON s.id = l.subscription_id
            WHERE s.user_id = ?
            ORDER BY l.sent_at DESC, l.id DESC
            LIMIT 25
            """,
            (user_id,),
        )
    return {"logs": rows}


@app.get("/api/reminders/preview")
def preview_due_reminders():
    with get_db() as db:
        due = find_due_reminders(db)
    return {"due_count": len(due), "due_alerts": due}


@app.post("/api/reminders/dispatch-now")
def dispatch_reminders_manual():
    """Allows local/demo users to trigger a reminder check from the dashboard."""
    with get_db() as db:
        summary = dispatch_due_reminders(db)
    return summary


@app.post("/api/cron/dispatch")
def dispatch_reminders_cron(x_cron_secret: str = Header(default="")):
    """Protected endpoint invoked daily by the GitHub Actions cron workflow."""
    expected = get_settings().cron_secret
    if not x_cron_secret or not secrets.compare_digest(x_cron_secret, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Cron-Secret header")

    with get_db() as db:
        summary = dispatch_due_reminders(db)
    return summary