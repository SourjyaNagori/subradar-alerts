from datetime import date, timedelta

from app.database import get_db, init_db, seed_demo_data
from app.services.reminder_engine import (
    advance_renewal_date,
    find_due_reminders,
    normalize_monthly_amount,
    record_alert_log,
)


def test_10_day_and_2_day_reminders_and_deduplication(tmp_path):
    db_file = str(tmp_path / "test_subradar.db")
    init_db(database_url="", sqlite_path=db_file)
    seed_demo_data(database_url="", sqlite_path=db_file)

    with get_db(database_url="", sqlite_path=db_file) as db:
        due = find_due_reminders(db, today=date.today())
        assert len(due) == 3  # Netflix (10d), Broadband (10d), Amazon Prime (2d)

        # Log one alert as sent and confirm the next run skips it
        first = due[0]
        record_alert_log(
            db,
            subscription_id=first["subscription_id"],
            renewal_date_target=first["renewal_date"],
            channel=first["channel"],
            lead_days_matched=first["days_left"],
            status="sent",
        )

        due_after = find_due_reminders(db, today=date.today())
        assert len(due_after) == 2


def test_advance_renewal_date_handles_month_end():
    assert advance_renewal_date(date(2026, 1, 31), "monthly") == date(2026, 2, 28)
    assert advance_renewal_date(date(2026, 1, 15), "quarterly") == date(2026, 4, 15)
    assert advance_renewal_date(date(2026, 5, 10), "yearly") == date(2027, 5, 10)


def test_normalize_monthly_amount():
    assert normalize_monthly_amount(1200.0, "yearly") == 100.0
    assert normalize_monthly_amount(300.0, "quarterly") == 100.0
    assert normalize_monthly_amount(649.0, "monthly") == 649.0