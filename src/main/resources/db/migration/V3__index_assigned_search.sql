-- Associate searches filter ownership before ordering and limiting the page.
-- See evidence/database-benchmark.json for the measured skewed-data scenario.
CREATE INDEX ix_investigation_assignee_created
    ON investigations (assignee, created_at DESC, id DESC);
