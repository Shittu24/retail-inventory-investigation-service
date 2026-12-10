CREATE TABLE investigations (
    id UUID PRIMARY KEY,
    source_system VARCHAR(64) NOT NULL,
    source_run_id VARCHAR(100) NOT NULL,
    reconciliation_id VARCHAR(100) NOT NULL,
    store_id VARCHAR(64) NOT NULL,
    sku VARCHAR(64) NOT NULL,
    expected_quantity INTEGER NOT NULL CHECK (expected_quantity BETWEEN 0 AND 1000000000),
    counted_quantity INTEGER NOT NULL CHECK (counted_quantity BETWEEN 0 AND 1000000000),
    observed_at TIMESTAMPTZ NOT NULL,
    description VARCHAR(2000) NOT NULL CHECK (length(trim(description)) > 0),
    priority VARCHAR(10) NOT NULL CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH')),
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_investigation_source UNIQUE (source_system, source_run_id, reconciliation_id),
    CONSTRAINT ck_actual_discrepancy CHECK (expected_quantity <> counted_quantity)
);
CREATE INDEX ix_investigation_store_created ON investigations (store_id, created_at DESC, id DESC);
CREATE INDEX ix_investigation_status_created ON investigations (status, created_at DESC, id DESC);
CREATE INDEX ix_investigation_created ON investigations (created_at DESC, id DESC);
