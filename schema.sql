-- Schema DDL for Airtel Care and Retention Database (data/care.db)

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS monthly_usage;
DROP TABLE IF EXISTS tickets;
DROP TABLE IF EXISTS subscribers;
DROP TABLE IF EXISTS plans;
DROP TABLE IF EXISTS agents;

CREATE TABLE plans (
    plan_id TEXT PRIMARY KEY,
    plan_name TEXT NOT NULL UNIQUE,
    line TEXT NOT NULL,
    monthly_price_inr REAL NOT NULL CHECK(monthly_price_inr > 0),
    data_cap_gb REAL NOT NULL CHECK(data_cap_gb >= 0)
);

CREATE TABLE subscribers (
    subscriber_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT UNIQUE,
    city TEXT NOT NULL,
    plan_id TEXT NOT NULL REFERENCES plans(plan_id),
    contract TEXT NOT NULL CHECK(contract IN ('month-to-month', 'one-year', 'two-year')),
    tenure_months INTEGER NOT NULL CHECK(tenure_months >= 1 AND tenure_months <= 72),
    monthly_charges_inr REAL NOT NULL CHECK(monthly_charges_inr > 0),
    support_calls_30d INTEGER NOT NULL DEFAULT 0 CHECK(support_calls_30d >= 0 AND support_calls_30d <= 20),
    autopay INTEGER NOT NULL CHECK(autopay IN (0, 1)),
    signup_date TEXT,
    last_updated TEXT,
    cancellation_reason TEXT,
    retention_offer_declined INTEGER NOT NULL DEFAULT 0 CHECK(retention_offer_declined IN (0, 1)),
    churned INTEGER NOT NULL DEFAULT 0 CHECK(churned IN (0, 1)),
    country TEXT NOT NULL DEFAULT 'India'
);

CREATE TABLE agents (
    agent_id TEXT PRIMARY KEY,
    agent_name TEXT NOT NULL,
    city TEXT NOT NULL,
    hours_before REAL NOT NULL,
    hours_after REAL NOT NULL
);

CREATE TABLE tickets (
    ticket_id TEXT PRIMARY KEY,
    subscriber_id TEXT NOT NULL REFERENCES subscribers(subscriber_id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    category TEXT NOT NULL,
    channel TEXT NOT NULL,
    priority TEXT NOT NULL,
    city TEXT NOT NULL,
    agent_id TEXT NOT NULL REFERENCES agents(agent_id),
    resolution_hours REAL CHECK(resolution_hours >= 0),
    text TEXT
);

CREATE TABLE monthly_usage (
    subscriber_id TEXT NOT NULL REFERENCES subscribers(subscriber_id) ON DELETE CASCADE,
    month TEXT NOT NULL,
    data_gb REAL NOT NULL CHECK(data_gb >= 0),
    PRIMARY KEY (subscriber_id, month)
);

CREATE INDEX idx_subscribers_plan ON subscribers(plan_id);
CREATE INDEX idx_subscribers_churn ON subscribers(churned);
CREATE INDEX idx_tickets_sub ON tickets(subscriber_id);
CREATE INDEX idx_usage_sub_month ON monthly_usage(subscriber_id, month);
