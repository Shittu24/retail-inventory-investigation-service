CREATE TABLE resolution_outbox (
    event_id UUID PRIMARY KEY,
    investigation_id UUID NOT NULL UNIQUE REFERENCES investigations(id),
    request_id VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    available_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    attempts INTEGER NOT NULL DEFAULT 0,
    published_at TIMESTAMPTZ,
    last_error VARCHAR(100)
);
CREATE INDEX ix_pending_outbox ON resolution_outbox (available_at, created_at)
    WHERE published_at IS NULL;

-- A durable local stand-in for a notification, NOT an email or external message.
-- The primary key makes redelivery safe for this particular database side effect.
CREATE TABLE notification_receipts (
    event_id UUID PRIMARY KEY REFERENCES resolution_outbox(event_id),
    investigation_id UUID NOT NULL REFERENCES investigations(id),
    request_id VARCHAR(64) NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
