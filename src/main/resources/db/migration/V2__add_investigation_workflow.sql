ALTER TABLE investigations ADD COLUMN assignee VARCHAR(64);
ALTER TABLE investigations ADD COLUMN resolution VARCHAR(2000);
ALTER TABLE investigations ADD COLUMN resolved_at TIMESTAMPTZ;

ALTER TABLE investigations ADD CONSTRAINT ck_workflow_state CHECK (
    (status = 'OPEN' AND resolution IS NULL AND resolved_at IS NULL)
    OR (status = 'IN_PROGRESS' AND assignee IS NOT NULL AND resolution IS NULL AND resolved_at IS NULL)
    OR (status = 'RESOLVED' AND assignee IS NOT NULL AND length(trim(resolution)) > 0
        AND resolution IS NOT NULL AND resolved_at IS NOT NULL)
);

-- Comments and workflow changes share one chronological, append-only API history.
-- There is deliberately no cascade delete: removing evidence must not erase history.
CREATE TABLE investigation_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    investigation_id UUID NOT NULL REFERENCES investigations(id),
    event_type VARCHAR(20) NOT NULL CHECK (event_type IN ('ASSIGNED', 'COMMENTED', 'STARTED', 'RESOLVED')),
    actor VARCHAR(64) NOT NULL,
    details VARCHAR(2000) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_investigation_events ON investigation_events(investigation_id, id);
