from contextlib import contextmanager
from datetime import date, timedelta
import sqlite3
from typing import Any, Iterator

import bcrypt

from app.config import get_settings


class DBConnection:
    """Thin wrapper supporting both local SQLite and production PostgreSQL."""

    def __init__(self, raw_conn: Any, is_postgres: bool) -> None:
        self._conn = raw_conn
        self.is_postgres = is_postgres

    def _adapt_sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.is_postgres else sql

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        cur = self._conn.cursor()
        cur.execute(self._adapt_sql(sql), params)
        return cur

    def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        cur = self.execute(sql, params)
        row = cur.fetchone()
        cur.close()
        return dict(row) if row is not None else None

    def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        cur = self.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        return [dict(r) for r in rows]

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


def get_db_engine_name(database_url: str | None = None) -> str:
    url = database_url if database_url is not None else get_settings().database_url
    if url.startswith(("postgres://", "postgresql://")):
        return "postgresql"
    return "sqlite"


@contextmanager
def get_db(
    database_url: str | None = None,
    sqlite_path: str | None = None,
) -> Iterator[DBConnection]:
    settings = get_settings()
    url = database_url if database_url is not None else settings.database_url
    is_pg = url.startswith(("postgres://", "postgresql://"))

    if is_pg:
        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(url, row_factory=dict_row)
    else:
        path = sqlite_path if sqlite_path is not None else settings.sqlite_path
        raw = sqlite3.connect(path, check_same_thread=False)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON;")

    db = DBConnection(raw, is_postgres=is_pg)
    try:
        yield db
        db.commit()
    finally:
        db.close()


def init_db(
    database_url: str | None = None,
    sqlite_path: str | None = None,
) -> None:
    with get_db(database_url=database_url, sqlite_path=sqlite_path) as db:
        id_col = "SERIAL PRIMARY KEY" if db.is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
        statements = [
            f"""
            CREATE TABLE IF NOT EXISTS users (
                id              {id_col},
                email           VARCHAR(255) UNIQUE NOT NULL,
                password_hash   VARCHAR(255) NOT NULL,
                is_demo         BOOLEAN DEFAULT FALSE,
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS alert_settings (
                user_id             INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                email_enabled       BOOLEAN DEFAULT TRUE,
                alert_email         VARCHAR(255),
                telegram_enabled    BOOLEAN DEFAULT FALSE,
                telegram_chat_id    VARCHAR(64),
                lead_days           INTEGER DEFAULT 10,
                final_nudge_days    INTEGER DEFAULT 2,
                updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS subscriptions (
                id                  {id_col},
                user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name                VARCHAR(120) NOT NULL,
                category            VARCHAR(40) NOT NULL,
                amount              NUMERIC(10, 2) NOT NULL,
                currency            VARCHAR(10) DEFAULT 'INR',
                billing_cycle       VARCHAR(20) NOT NULL,
                next_renewal_date   DATE NOT NULL,
                payment_method      VARCHAR(60),
                status              VARCHAR(20) DEFAULT 'active',
                notes               TEXT,
                created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS alert_logs (
                id                  {id_col},
                subscription_id     INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
                renewal_date_target DATE NOT NULL,
                channel             VARCHAR(20) NOT NULL,
                lead_days_matched   INTEGER NOT NULL,
                status              VARCHAR(20) NOT NULL,
                error_message       TEXT,
                sent_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (subscription_id, renewal_date_target, channel, lead_days_matched)
            )
            """,
        ]
        for stmt in statements:
            db.execute(stmt)


def seed_demo_data(
    database_url: str | None = None,
    sqlite_path: str | None = None,
) -> int:
    """Creates a realistic demo workspace if one does not already exist."""
    with get_db(database_url=database_url, sqlite_path=sqlite_path) as db:
        existing = db.fetchone("SELECT id FROM users WHERE email = ?", ("demo@subradar.app",))
        if existing:
            return int(existing["id"])

        pw_hash = bcrypt.hashpw(b"demo1234", bcrypt.gensalt()).decode("utf-8")
        user = db.fetchone(
            """
            INSERT INTO users (email, password_hash, is_demo)
            VALUES (?, ?, ?)
            RETURNING id
            """,
            ("demo@subradar.app", pw_hash, True),
        )
        user_id = int(user["id"])

        db.execute(
            """
            INSERT INTO alert_settings (
                user_id, email_enabled, alert_email,
                telegram_enabled, telegram_chat_id, lead_days, final_nudge_days
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, True, "demo@subradar.app", False, "", 10, 2),
        )

        today = date.today()
        sample_subs = [
            ("Netflix Standard", "OTT", 649.00, "INR", "monthly", today + timedelta(days=10), "UPI AutoPay", "2 screens HD plan"),
            ("Amazon Prime", "OTT", 1499.00, "INR", "yearly", today + timedelta(days=2), "HDFC Credit Card", "Annual Prime + Music"),
            ("JioHotstar Super", "OTT", 899.00, "INR", "yearly", today + timedelta(days=24), "UPI AutoPay", "Sports + OTT bundle"),
            ("Spotify Individual", "Music", 119.00, "INR", "monthly", today + timedelta(days=14), "UPI AutoPay", "Ad-free music"),
            ("Broadband Fiber", "Utility", 999.00, "INR", "monthly", today + timedelta(days=10), "Debit Card", "Home 100 Mbps plan"),
        ]
        for name, cat, amt, cur, cycle, renew_dt, method, notes in sample_subs:
            db.execute(
                """
                INSERT INTO subscriptions (
                    user_id, name, category, amount, currency,
                    billing_cycle, next_renewal_date, payment_method, status, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (user_id, name, cat, amt, cur, cycle, renew_dt.isoformat(), method, notes),
            )
        return user_id