from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_dashboard_settings_and_cron_dispatch(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "api_test.db"))
    monkeypatch.setenv("CRON_SECRET", "unit-test-secret")
    monkeypatch.setenv("BREVO_API_KEY", "")
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            # 1. Dashboard loads
            home = client.get("/")
            assert home.status_code == 200
            assert "SubRadar Alerts" in home.text

            # 2. Enable both Email and Telegram opt-in
            upd = client.put(
                "/api/settings",
                json={
                    "email_enabled": True,
                    "alert_email": "tester@example.com",
                    "telegram_enabled": True,
                    "telegram_chat_id": "987654321",
                    "lead_days": 10,
                    "final_nudge_days": 2,
                },
            )
            assert upd.status_code == 200

            # 3. Test alert endpoint works in dry-run locally
            t_resp = client.post(
                "/api/settings/test-alert",
                json={"channel": "telegram", "destination": "987654321"},
            )
            assert t_resp.status_code == 200
            assert t_resp.json()["ok"] is True

            # 4. Cron rejects bad secret
            bad_cron = client.post("/api/cron/dispatch", headers={"X-Cron-Secret": "wrong"})
            assert bad_cron.status_code == 401

            # 5. Cron dispatches 3 due plans x 2 channels = 6 alerts on first run
            first_run = client.post("/api/cron/dispatch", headers={"X-Cron-Secret": "unit-test-secret"})
            assert first_run.status_code == 200
            assert first_run.json()["sent"] == 6

            # 6. Second run same day sends 0 duplicates
            second_run = client.post("/api/cron/dispatch", headers={"X-Cron-Secret": "unit-test-secret"})
            assert second_run.status_code == 200
            assert second_run.json()["checked"] == 0

            # 7. Logs recorded
            logs = client.get("/api/alert-logs")
            assert logs.status_code == 200
            assert len(logs.json()["logs"]) == 6
    finally:
        get_settings.cache_clear()