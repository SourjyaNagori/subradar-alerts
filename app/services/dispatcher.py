from datetime import date
from typing import Any

from app.database import DBConnection
from app.services.email_notifier import send_email_alert
from app.services.reminder_engine import find_due_reminders, record_alert_log
from app.services.telegram_notifier import send_telegram_alert


def format_reminder_message(alert: dict[str, Any]) -> tuple[str, str]:
    days = alert["days_left"]
    urgency = "Final Reminder" if days <= 2 else f"{days}-Day Advance Notice"
    subject = f"[SubRadar] {urgency}: {alert['subscription_name']} renews on {alert['renewal_date']}"
    body = (
        f"SubRadar Renewal Alert ({urgency})\n"
        f"Service: {alert['subscription_name']} ({alert['category']})\n"
        f"Amount: {alert['currency']} {alert['amount']:.2f} ({alert['billing_cycle']})\n"
        f"Renewal Date: {alert['renewal_date']} (in {days} days)\n"
        f"Payment Method: {alert['payment_method']}\n\n"
        f"Cancel or pause before the renewal date if you no longer need this plan."
    )
    return subject, body


def dispatch_due_reminders(
    db: DBConnection,
    today: date | None = None,
) -> dict[str, Any]:
    due_alerts = find_due_reminders(db, today=today)
    sent_count = 0
    failed_count = 0
    results: list[dict[str, Any]] = []

    for alert in due_alerts:
        subject, body = format_reminder_message(alert)

        if alert["channel"] == "email":
            outcome = send_email_alert(alert["destination"], subject, body)
        elif alert["channel"] == "telegram":
            outcome = send_telegram_alert(alert["destination"], body)
        else:
            outcome = {"ok": False, "mode": "unknown", "detail": f"Unsupported channel: {alert['channel']}"}

        status = "sent" if outcome["ok"] else "failed"
        note = outcome["detail"] if (not outcome["ok"] or outcome["mode"] == "dry-run") else None

        # Clear any earlier failed attempt for this exact window before logging
        db.execute(
            """
            DELETE FROM alert_logs
            WHERE subscription_id = ?
              AND renewal_date_target = ?
              AND channel = ?
              AND lead_days_matched = ?
              AND status != 'sent'
            """,
            (
                alert["subscription_id"],
                alert["renewal_date"],
                alert["channel"],
                alert["days_left"],
            ),
        )

        record_alert_log(
            db,
            subscription_id=alert["subscription_id"],
            renewal_date_target=alert["renewal_date"],
            channel=alert["channel"],
            lead_days_matched=alert["days_left"],
            status=status,
            error_message=note,
        )

        if outcome["ok"]:
            sent_count += 1
        else:
            failed_count += 1

        results.append(
            {
                "subscription": alert["subscription_name"],
                "channel": alert["channel"],
                "destination": alert["destination"],
                "days_left": alert["days_left"],
                "status": status,
                "mode": outcome["mode"],
                "detail": outcome["detail"],
            }
        )

    return {
        "checked": len(due_alerts),
        "sent": sent_count,
        "failed": failed_count,
        "results": results,
    }


def send_test_notification(channel: str, destination: str) -> dict[str, Any]:
    subject = "[SubRadar] Test Alert Connected Successfully"
    body = (
        "SubRadar Test Alert\n"
        "Your notification channel is wired up and ready.\n"
        "You will receive automatic renewal warnings before your OTT and recurring plans renew."
    )
    if channel == "email":
        return send_email_alert(destination, subject, body)
    if channel == "telegram":
        return send_telegram_alert(destination, body)
    return {"ok": False, "mode": "unknown", "detail": "Channel must be 'email' or 'telegram'."}