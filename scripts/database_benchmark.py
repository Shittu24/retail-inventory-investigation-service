"""Measure an ownership-filtered search before/after an index, on disposable data."""

import json
import os
from pathlib import Path
import secrets
import statistics
import subprocess
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
NAME = "investigation-query-" + uuid.uuid4().hex[:12]
ENV = dict(os.environ, POSTGRES_PASSWORD=secrets.token_urlsafe(24))


def docker(*args, sql=None):
    result = subprocess.run(["docker", *args], input=sql, text=True,
                            capture_output=True, env=ENV, timeout=180)
    if result.returncode:
        raise RuntimeError(result.stderr[-1500:])
    return result.stdout.strip()


def query(sql):
    return docker("exec", "-i", NAME, "psql", "-U", "postgres", "-d", "postgres",
                  "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", sql=sql)


def measure():
    statement = """EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
        SELECT * FROM investigations WHERE assignee = 'associate-1'
        ORDER BY created_at DESC, id DESC LIMIT 21 OFFSET 0;"""
    query(statement)  # Warm the same query before recording repeated samples.
    plans = [json.loads(query(statement))[0] for _ in range(7)]
    return {"median_execution_ms": statistics.median(p["Execution Time"] for p in plans),
            "samples_ms": [p["Execution Time"] for p in plans], "representative_plan": plans[-1]}


def main():
    try:
        docker("run", "-d", "--name", NAME, "-e", "POSTGRES_PASSWORD", "postgres:17-alpine")
        for _ in range(60):
            try:
                query("SELECT 1;")
                break
            except RuntimeError:
                time.sleep(1)
        else:
            raise RuntimeError("PostgreSQL did not start")

        migrations = ROOT / "src/main/resources/db/migration"
        query((migrations / "V1__create_investigations.sql").read_text())
        query((migrations / "V2__add_investigation_workflow.sql").read_text())
        query("""
            INSERT INTO investigations
                (id, source_system, source_run_id, reconciliation_id, store_id, sku,
                 expected_quantity, counted_quantity, observed_at, description, priority, assignee, created_at)
            SELECT md5('benchmark-' || n)::uuid, 'benchmark', 'synthetic-200k', n::text,
                   'ST-0001', 'SKU-00001', 92, 89, '2026-01-01'::timestamptz,
                   'Synthetic benchmark record', 'HIGH',
                   CASE WHEN n <= 2000 THEN 'associate-1' ELSE 'associate-2' END,
                   '2026-01-01'::timestamptz + n * interval '1 second'
            FROM generate_series(1, 200000) n;
            ANALYZE investigations;
        """)
        before = measure()
        query("CREATE INDEX ix_investigation_assignee_created ON investigations (assignee, created_at DESC, id DESC);")
        query("ANALYZE investigations;")
        after = measure()
        evidence = {
            "rows": 200000, "matching_rows": 2000, "samples_per_variant": 7,
            "postgres_version": query("SHOW server_version;"),
            "scenario": "Skewed ownership: the requested associate owns older records; first page of 21 rows.",
            "limits": "Warm local SQL microbenchmark, not API latency or production capacity. Fixed before-then-after order.",
            "before": before, "after": after,
        }
        output = ROOT / "evidence/database-benchmark.json"
        output.parent.mkdir(exist_ok=True)
        output.write_text(json.dumps(evidence, indent=2) + "\n")
        print(json.dumps({"before_ms": before["median_execution_ms"],
                          "after_ms": after["median_execution_ms"]}))
    finally:
        docker("rm", "--force", "--volumes", NAME)


if __name__ == "__main__":
    main()
