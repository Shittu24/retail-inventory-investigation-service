-- Shared usage throttle, not a billing budget. A restart does not reset it.
CREATE TABLE ai_request_gate (
    id integer PRIMARY KEY CHECK (id = 1),
    last_request timestamptz NOT NULL
);
INSERT INTO ai_request_gate (id, last_request) VALUES (1, '-infinity');
