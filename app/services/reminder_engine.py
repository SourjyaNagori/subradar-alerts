import calendar
from datetime import date
from typing import Any

from app.database import DBConnection


def normalize_monthly_amount(amount: float, billing_cycle: str) -> float:
    cycle = billing_cycle.lower()
    if cycle == "yearly":
        return round(amount / 12.0, 2)
    if cycle == "quarterly":
        return round(amount / 3.0, 2)
    return round(amount, 2)


def advance_renewal_date(current_date: date, billing_cycle: str) -> date:
    cycle = billing_cycle.lower()
    months_to_add = {"monthly": 1, "quarterly": 3, "yearly": 12}.get(cycle, 1)

    total_months = (current_date.year * 12 + (current_date.month - 1)) + months_to_add
    target_year, target_month_zero = divmod(total_months, 12)
    target_month = target_month_zero + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    target_day = min(current_date.day, max_day)
    return date(target_year, target_month, target_day)


def _to_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def find_due_reminders(
    db: DBConnection,
    today: date | None = None,
) -> list[dict[str, Any]]:
    """
    Finds active subscriptions whose next_renewal_date hits either the user's
    configured lead_days (default 10) or final_nudge_days (default 2),
    excluding alerts already successfully dispatched for that renewal cycle.
    """
    ref_date = today or date.today()

    rows = db.fetchall(
        """
        SELECT
            s.id AS subscription_id,
            s.user_id,
            s.name,
            s.category,
            s.amount,
            s.currency,
            s.billing_cycle,
            s.next_renewal_date,
            s.payment_method,
            a.email_enabled,
            a.alert_email,
            a.telegram_enabled,
            a.telegram_chat_id,
            a.lead_days,
            a.final_nudge_days
        FROM subscriptions s
        JOIN alert_settings a ON a.user_id = s.user_id
        WHERE s.status = 'active'
        """
    )

    due_alerts: list[dict[str, Any]] = []

    for row in rows:
        renewal_dt = _to_date(row["next_renewal_date"])
        days_left = (renewal_dt - ref_date).days

        target_windows = {int(row["lead_days"])}
        if row["final_nudge_days"] and int(row["final_nudge_days"]) > 0:
            target_windows.add(int(row["final_nudge_days"]))

        if days_left not in target_windows:
            continue

        channels: list[tuple[str, str]] = []
        if row["email_enabled"] and row["alert_email"]:
            channels.append(("email", str(row["alert_email"]).strip()))
        if row["telegram_enabled"] and row["telegram_chat_id"]:
            channels.append(("telegram", str(row["telegram_chat_id"]).strip()))

        for channel, destination in channels:
            already_sent = db.fetchone(
                """
                SELECT id FROM alert_logs
                WHERE subscription_id = ?
                  AND renewal_date_target = ?
                  AND channel = ?
                  AND lead_days_matched = ?
                  AND status = 'sent'
                """,
                (row["subscription_id"], renewal_dt.isoformat(), channel, days_left),
            )
            if already_sent:
                continue

            due_alerts.append(
                {
                    "subscription_id": int(row["subscription_id"]),
                    "user_id": int(row["user_id"]),
                    "subscription_name": row["name"],
                    "category": row["category"],
                    "amount": float(row["amount"]),
                    "currency": row["currency"],
                    "billing_cycle": row["billing_cycle"],
                    "renewal_date": renewal_dt.isoformat(),
                    "payment_method": row["payment_method"] or "Unspecified",
                    "days_left": days_left,
                    "channel": channel,
                    "destination": destination,
                }
            )

    return due_alerts


def record_alert_log(
    db: DBConnection,
    subscription_id: int,
    renewal_date_target: str,
    channel: str,
    lead_days_matched: int,
    status: str,
    error_message: str | None = None,
) -> None:
    db.execute(
        """
        INSERT INTO alert_logs (
            subscription_id, renewal_date_target, channel,
            lead_days_matched, status, error_message
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            subscription_id,
            renewal_date_target,
            channel,
            lead_days_matched,
            status,
            error_message,
        ),
    )