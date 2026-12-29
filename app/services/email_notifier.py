from email.message import EmailMessage
import smtplib
from typing import Any

import httpx

from app.config import get_settings


def send_email_alert(to_email: str, subject: str, body_text: str) -> dict[str, Any]:
    """
    Sends an email via Brevo HTTP API if BREVO_API_KEY is configured,
    falls back to SMTP if SMTP_HOST is configured, or runs in safe local dry-run mode.
    """
    settings = get_settings()

    if settings.brevo_api_key:
        try:
            resp = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": settings.brevo_api_key,
                    "content-type": "application/json",
                },
                json={
                    "sender": {"name": "SubRadar Alerts", "email": settings.mail_from},
                    "to": [{"email": to_email}],
                    "subject": subject,
                    "textContent": body_text,
                    "htmlContent": f"<pre style='font-family:sans-serif;white-space:pre-wrap'>{body_text}</pre>",
                },
                timeout=15.0,
            )
            if 200 <= resp.status_code < 300:
                return {"ok": True, "mode": "brevo", "detail": "Delivered via Brevo API"}
            return {"ok": False, "mode": "brevo", "detail": f"Brevo error {resp.status_code}: {resp.text[:200]}"}
        except Exception as exc:
            return {"ok": False, "mode": "brevo", "detail": str(exc)}

    if settings.smtp_host and settings.smtp_user and settings.smtp_password:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = settings.mail_from or settings.smtp_user
            msg["To"] = to_email
            msg.set_content(body_text)

            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                server.starttls()
                server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
            return {"ok": True, "mode": "smtp", "detail": "Delivered via SMTP"}
        except Exception as exc:
            return {"ok": False, "mode": "smtp", "detail": str(exc)}

    print(f"[DRY-RUN EMAIL] To: {to_email} | Subject: {subject}\n{body_text}\n")
    return {
        "ok": True,
        "mode": "dry-run",
        "detail": "Dry-run: logged to terminal (add BREVO_API_KEY or SMTP creds in .env for live email)",
    }