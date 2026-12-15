-- Predictions are append-only context, never replacements for count evidence.
CREATE TABLE investigation_analytics_context (
    investigation_id UUID NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    as_of DATE NOT NULL,
    payload JSONB NOT NULL,
    attached_by VARCHAR(100) NOT NULL,
    attached_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (investigation_id, as_of)
);
