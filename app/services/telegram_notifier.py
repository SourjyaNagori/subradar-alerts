from typing import Any

import httpx

from app.config import get_settings


def send_telegram_alert(chat_id: str, message_text: str) -> dict[str, Any]:
    """
    Sends a Telegram message via the Bot API if TELEGRAM_BOT_TOKEN is configured,
    or runs in safe local dry-run mode.
    """
    settings = get_settings()

    if settings.telegram_bot_token:
        try:
            url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
            resp = httpx.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": message_text,
                    "parse_mode": "HTML",
                },
                timeout=15.0,
            )
            data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            if resp.status_code == 200 and data.get("ok"):
                return {"ok": True, "mode": "telegram", "detail": "Delivered via Telegram Bot API"}
            desc = data.get("description") or resp.text[:200]
            return {"ok": False, "mode": "telegram", "detail": f"Telegram error: {desc}"}
        except Exception as exc:
            return {"ok": False, "mode": "telegram", "detail": str(exc)}

    print(f"[DRY-RUN TELEGRAM] Chat ID: {chat_id}\n{message_text}\n")
    return {
        "ok": True,
        "mode": "dry-run",
        "detail": "Dry-run: logged to terminal (add TELEGRAM_BOT_TOKEN in .env for live Telegram)",
    }