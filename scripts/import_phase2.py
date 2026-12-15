"""Import same-run observed shortages and attach frozen Phase 2 predictions.

No training, cloud access or model deserialization. The saved 14-day sales and
28-day count-discovered shortage batches are read through SQLite in read-only mode.
"""
import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
import getpass
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import urllib.parse

from import_phase1 import ApiClient, fingerprint, identifier, observed_time, save_report


def connect(path):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def validate_batches(risk_manifest, forecast_manifest, risk_rows, forecast_rows):
    """Validate every saved prediction, not just the three demo positions."""
    run = risk_manifest["run_id"]
    origin = date.fromisoformat(risk_manifest["as_of"])
    for manifest, kind, horizon in [(risk_manifest, "risk", 28), (forecast_manifest, "forecast", 14)]:
        if (manifest["status"] != "passed" or manifest["kind"] != kind
                or manifest["run_id"] != run or manifest["as_of"] != origin.isoformat()
                or manifest["horizon"] != horizon or manifest["future_actuals_required"] is not False
                or manifest["history_sha256"] != risk_manifest["history_sha256"]
                or manifest["training_labels_end"] != risk_manifest["training_labels_end"]
                or date.fromisoformat(manifest["training_labels_end"]) > origin):
            raise ValueError("Incompatible batch provenance")
    risk = {}
    classes = ("LOW", "MEDIUM", "HIGH")
    for row in risk_rows:
        key = row["store_id"], row["sku"]
        probabilities = [row["p_" + name.lower()] for name in classes]
        if (key in risk or row["run_id"] != run or row["as_of"] != origin.isoformat()
                or row["model_version"] != risk_manifest["model_sha256"]
                or row["target_start"] != (origin + timedelta(days=1)).isoformat()
                or row["target_end"] != (origin + timedelta(days=28)).isoformat()
                or any(not isinstance(p, (int, float)) or not math.isfinite(p) or not 0 <= p <= 1 for p in probabilities)
                or not math.isclose(sum(probabilities), 1, abs_tol=1e-8)
                or row["risk_class"] != classes[max(range(3), key=probabilities.__getitem__)]):
            raise ValueError("Invalid risk prediction")
        risk[key] = row
    forecast = defaultdict(list)
    for row in forecast_rows:
        key = row["store_id"], row["sku"]
        h, units = row["horizon"], row["predicted_units"]
        if (type(h) is not int or not 1 <= h <= 14 or row["run_id"] != run
                or row["as_of"] != origin.isoformat() or row["model_version"] != forecast_manifest["model_sha256"]
                or row["target_date"] != (origin + timedelta(days=h)).isoformat()
                or not isinstance(units, (int, float)) or not math.isfinite(units) or units < 0):
            raise ValueError("Invalid forecast day")
        forecast[key].append(row)
    if set(risk) != set(forecast) or len(risk) != risk_manifest["positions"] or len(risk) != forecast_manifest["positions"]:
        raise ValueError("Risk and forecast grids must match")
    if len(risk_rows) != risk_manifest["rows"] or len(forecast_rows) != forecast_manifest["rows"]:
        raise ValueError("Batch row count mismatch")
    for rows in forecast.values():
        rows.sort(key=lambda row: row["horizon"])
        if [row["horizon"] for row in rows] != list(range(1, 15)):
            raise ValueError("Missing or duplicate forecast day")
    return risk, forecast


def risk_context(row, completed_counts, model_hash):
    # Model predictions are not observed labels. This display policy withholds
    # a class when there is no completed count in the preceding 28 days.
    known = completed_counts > 0
    return dict(coverage="AVAILABLE" if known else "UNKNOWN",
                completedCountsLast28Days=completed_counts, modelSha256=model_hash,
                targetStart=row["target_start"], targetEnd=row["target_end"],
                riskClass=row["risk_class"] if known else None,
                pLow=row["p_low"] if known else None,
                pMedium=row["p_medium"] if known else None,
                pHigh=row["p_high"] if known else None)


def prepare(root, limit=3):
    if limit < 1 or limit > 100:
        raise ValueError("Choose 1 to 100 observed shortages for this demonstration")
    base = root / "output/phase2"
    risk_dir = base / "risk-batch-2027-01-27"
    forecast_dir = base / "forecast14-batch-2027-01-27"
    for directory in (risk_dir, forecast_dir):
        if (directory / "INCOMPLETE").exists():
            raise ValueError("Incomplete prediction batch")
    rm = json.loads((risk_dir / "manifest.json").read_text())
    fm = json.loads((forecast_dir / "manifest.json").read_text())
    run = identifier(rm["run_id"], 100)
    origin = date.fromisoformat(rm["as_of"])
    run_dir = base / run
    source_manifest = json.loads((run_dir / "manifest.json").read_text())
    if source_manifest["run_id"] != run:
        raise ValueError("Source run mismatch")
    files = [risk_dir / "manifest.json", risk_dir / "predictions.sqlite",
             forecast_dir / "manifest.json", forecast_dir / "predictions.sqlite",
             base / "risk-model-v1/final-model.joblib", base / "forecast-coverage-v1/final-14.joblib",
             run_dir / "manifest.json", run_dir / "operational/physical_count.csv",
             run_dir / "operational/inventory_snapshot.csv"]
    hashes = {p.relative_to(root).as_posix(): fingerprint(p) for p in files}
    if fingerprint(files[4]) != rm["model_sha256"] or fingerprint(files[5]) != fm["model_sha256"]:
        raise ValueError("Model version mismatch")
    for name in ("physical_count", "inventory_snapshot"):
        if fingerprint(run_dir / "operational" / (name + ".csv")) != source_manifest["tables"][name]["sha256"]:
            raise ValueError("Source export fingerprint mismatch")
    with connect(files[1]) as con:
        risk_rows = [dict(row) for row in con.execute("SELECT * FROM risk_scores")]
    with connect(files[3]) as con:
        forecast_rows = [dict(row) for row in con.execute("SELECT * FROM forecasts")]
    risks, forecasts = validate_batches(rm, fm, risk_rows, forecast_rows)
    warehouse = base / "warehouse-392d.sqlite"
    with connect(warehouse) as con:
        loaded = con.execute("SELECT manifest_hash, status FROM bronze_runs WHERE run_id=?", (run,)).fetchone()
        if not loaded or loaded["status"] != "complete" or loaded["manifest_hash"] != fingerprint(run_dir / "manifest.json"):
            raise ValueError("Warehouse and immutable source run differ")
        # Reproduce the exact history fingerprint used by the saved models.
        digest = hashlib.sha256()
        for row in con.execute("""SELECT store_id,sku,sales_date,sold_units,received_units,
                completed_counts,discovered_shortage_units FROM fct_daily_product_store
                WHERE run_id=? AND sales_date<=? ORDER BY store_id,sku,sales_date""", (run, origin.isoformat())):
            digest.update((json.dumps(list(row), separators=(",", ":")) + "\n").encode())
        if digest.hexdigest() != rm["history_sha256"]:
            raise ValueError("Warehouse history differs from the prediction batch")
        # Choose count evidence on the issue day. Predictions are issued after
        # that simulated day ends, not forecasts that predicted this past count.
        counts = [dict(row) for row in con.execute("""SELECT * FROM fct_inventory_reconciliation
                WHERE run_id=? AND counted_at>=? AND counted_at<? AND variance_qty<0
                ORDER BY count_id LIMIT ?""", (run, origin.isoformat(), (origin + timedelta(days=1)).isoformat(), limit))]
        if not counts:
            raise ValueError("No observed shortages on the prediction issue date")
        coverage = {(row["store_id"], row["sku"]): row["counts"] for row in con.execute("""
                SELECT store_id,sku,SUM(completed_counts) counts FROM fct_daily_product_store
                WHERE run_id=? AND sales_date BETWEEN ? AND ? GROUP BY store_id,sku
                """, (run, (origin - timedelta(days=27)).isoformat(), origin.isoformat()))}
    wanted_counts = {row["count_id"] for row in counts}
    wanted_snapshots = {row["baseline_snapshot_id"] for row in counts}
    with files[7].open(newline="", encoding="utf-8") as stream:
        originals = {row["count_id"]: row for row in csv.DictReader(stream) if row["count_id"] in wanted_counts}
    with files[8].open(newline="", encoding="utf-8") as stream:
        snapshots = {row["inventory_snapshot_id"]: row for row in csv.DictReader(stream) if row["inventory_snapshot_id"] in wanted_snapshots}
    records = []
    artifact_hash = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    for row in counts:
        key = row["store_id"], row["sku"]
        original = originals[row["count_id"]]
        snapshot = snapshots[row["baseline_snapshot_id"]]
        if (any(str(row[field]) != original[field] for field in ("store_id", "sku", "counted_at", "counted_qty"))
                or original["count_status"] != "COMPLETED"
                or snapshot["store_id"] != row["store_id"] or snapshot["sku"] != row["sku"]
                or int(snapshot["system_qty"]) != row["baseline_system_qty"]
                or snapshot["snapshot_ts"] != row["baseline_snapshot_ts"]
                or snapshot["snapshot_ts"] >= row["counted_at"]
                or row["expected_system_qty"] != row["baseline_system_qty"] + row["receipts_since_snapshot_qty"] - row["sales_since_snapshot_qty"]
                or row["variance_qty"] != row["counted_qty"] - row["expected_system_qty"]):
            raise ValueError("Count evidence differs from its pre-correction source")
        parent = dict(sourceSystem="phase2-reconciliation", sourceRunId=run,
                      reconciliationId=identifier(row["count_id"], 100), storeId=identifier(key[0]), sku=identifier(key[1]),
                      expectedQuantity=row["expected_system_qty"], countedQuantity=row["counted_qty"],
                      observedAt=observed_time(row["counted_at"], "+00:00"), priority="MEDIUM",
                      description="Observed Phase 2 simulated count discrepancy. Expected = prior baseline + receipts - sales, before correction. Naive simulation time interpreted as UTC. Priority is an import setting; cause is unknown.")
        context = dict(runId=run, storeId=key[0], sku=key[1], asOf=origin.isoformat(),
                       trainingLabelsEnd=rm["training_labels_end"], historySha256=rm["history_sha256"], artifactSha256=artifact_hash,
                       risk=risk_context(risks[key], coverage[key], rm["model_sha256"]),
                       forecast=dict(coverage="AVAILABLE", modelSha256=fm["model_sha256"], days=[dict(horizon=r["horizon"], targetDate=r["target_date"], predictedUnits=r["predicted_units"]) for r in forecasts[key]]))
        records.append(dict(status="pending", payload=parent, context=context))
    if hashes != {p.relative_to(root).as_posix(): fingerprint(p) for p in files}:
        raise ValueError("Artifacts changed while reading")
    return dict(schema_version=1, mode="dry-run", status="prepared", source_offset_assumption="+00:00",
                run_id=run, as_of=origin.isoformat(), risk_rows_validated=len(risk_rows), forecast_rows_validated=len(forecast_rows),
                source_sha256=hashes, records=records)


def existing_parent(client, payload):
    """A duplicate source key is reusable only after checking its actual evidence."""
    query = urllib.parse.urlencode({"storeId": payload["storeId"], "sku": payload["sku"], "size": 100})
    for page in range(100001):
        status, result = client.request("GET", f"/investigations?{query}&page={page}")
        if status != 200:
            raise ValueError("Cannot verify duplicate evidence")
        for item in result["items"]:
            if all(item[field] == payload[field] for field in ("sourceSystem", "sourceRunId", "reconciliationId")):
                if (any(item[field] != payload[field] for field in ("storeId", "sku", "expectedQuantity", "countedQuantity"))
                        or datetime.fromisoformat(item["observedAt"]) != datetime.fromisoformat(payload["observedAt"])):
                    raise ValueError("Duplicate reference contains different evidence")
                return item["id"]
        if not result["hasNext"]:
            break
    raise ValueError("Duplicate reference could not be found")


def execute(report, path, client=None):
    report["mode"] = "apply" if client else "dry-run"
    save_report(report, path)
    for record in report["records"]:
        if client is None:
            record["status"] = "would_attach"
            continue
        record["status"] = "in_flight"
        save_report(report, path)
        try:
            status, result = client.create(record["payload"])
            if status == 201:
                record["investigation_id"] = result["id"]
                record["parent"] = "created"
            elif status == 409:
                record["investigation_id"] = existing_parent(client, record["payload"])
                record["parent"] = "verified_existing"
            else:
                raise ValueError("Parent submission did not succeed")
            record["status"] = "parent_saved"
            save_report(report, path)
            status, csrf = client.request("GET", "/csrf")
            if status != 200:
                raise ValueError("Cannot acquire CSRF token")
            status, result = client.request("POST", f"/investigations/{record['investigation_id']}/analytics-context", record["context"], csrf)
            record["http_status"] = status
            if status not in (200, 201):
                raise ValueError("Context submission did not succeed")
            record["status"] = "attached" if status == 201 else "already_attached"
        except (Exception, KeyboardInterrupt):
            record["status"] = "needs_review"
            record["reason"] = "Partial or uncertain write; inspect report/server and rerun the same source identity. No automatic POST retry."
            save_report(report, path)
            break
        save_report(report, path)
    okay = all(row["status"] in ("attached", "already_attached", "would_attach") for row in report["records"])
    report["status"] = "completed" if okay else "needs_attention"
    save_report(report, path)
    return 0 if okay else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analytics-root", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--base-url")
    args = parser.parse_args()
    if args.report.exists(): parser.error("Choose a new report path")
    if args.apply and not args.base_url: parser.error("--apply requires --base-url")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    report = prepare(args.analytics_root, args.limit)
    client = None
    if args.apply:
        password = os.environ.get("INVESTIGATION_PASSWORD") or getpass.getpass("Manager password: ")
        client = ApiClient(args.base_url, "manager-1", password)
    code = execute(report, args.report, client)
    print(json.dumps({"status": report["status"], "counts": report["counts"], "report": str(args.report)}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
