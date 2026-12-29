CREATE TABLE IF NOT EXISTS users (
    id              SERIAL PRIMARY KEY,
    email           VARCHAR(255) UNIQUE NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    is_demo         BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS alert_settings (
    user_id             INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    email_enabled       BOOLEAN DEFAULT TRUE,
    alert_email         VARCHAR(255),
    telegram_enabled    BOOLEAN DEFAULT FALSE,
    telegram_chat_id    VARCHAR(64),
    lead_days           INTEGER DEFAULT 10,
    final_nudge_days    INTEGER DEFAULT 2,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id                  SERIAL PRIMARY KEY,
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
);

CREATE TABLE IF NOT EXISTS alert_logs (
    id                  SERIAL PRIMARY KEY,
    subscription_id     INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
    renewal_date_target DATE NOT NULL,
    channel             VARCHAR(20) NOT NULL,
    lead_days_matched   INTEGER NOT NULL,
    status              VARCHAR(20) NOT NULL,
    error_message       TEXT,
    sent_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (subscription_id, renewal_date_target, channel, lead_days_matched)
);