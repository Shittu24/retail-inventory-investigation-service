"""Import observed Phase 1 shortages through the investigation API.

Dry-run is the default. Uses only the standard library and local CSV exports.
The dataset ID must remain the same on reruns. It is an operator-supplied
namespace because the existing Gold export does not contain a pipeline run ID.
"""

import argparse
import base64
from collections import Counter
import csv
from datetime import datetime, timezone
import getpass
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request


SOURCE = "phase1-reconciliation"


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identifier(value, maximum=64):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1," + str(maximum) + "}", value):
        raise ValueError("Invalid identifier")
    return value


def quantity(value):
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError("Quantity must be a nonnegative integer")
    number = int(value)
    if number > 1_000_000_000:
        raise ValueError("Quantity exceeds API limit")
    return number


def observed_time(value, offset):
    observed = datetime.fromisoformat(value)
    if observed.tzinfo is None:
        # Simulation timestamps have no timezone. Never silently use host time.
        zone = datetime.fromisoformat("2000-01-01T00:00:00" + offset).tzinfo
        if zone is None:
            raise ValueError("Explicit source offset required")
        observed = observed.replace(tzinfo=zone)
    return observed.isoformat()


def prepare(export_dir, counts_dir, dataset_id, offset, priority="MEDIUM", limit=None):
    """Validate the complete export before selecting any rows to submit."""
    identifier(dataset_id, 100)
    if not re.fullmatch(r"[+-](?:0\d|1[0-3]):[0-5]\d|[+-]14:00", offset):
        raise ValueError("Source offset must be explicit, e.g. +00:00")
    if priority not in ("LOW", "MEDIUM", "HIGH"):
        raise ValueError("Invalid operational priority")
    if limit is not None and limit < 1:
        raise ValueError("Limit must be positive")

    manifest_path = export_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tables = {}
    for name in ("Reconciliation", "Counts"):
        path = export_dir / (name + ".csv")
        metadata = manifest["files"][name]
        if fingerprint(path) != metadata["sha256"]:
            raise ValueError(name + " does not match the export manifest")
        tables[name] = read_csv(path)
        if len(tables[name]) != metadata["rows"]:
            raise ValueError(name + " row count does not match manifest")

    def index(rows):
        result = {}
        for row in rows:
            key = identifier(row["count_id"], 100)
            if key in result:
                raise ValueError("Duplicate count_id in source files")
            result[key] = row
        return result

    count_files = sorted(counts_dir.rglob("*.csv"))
    if not count_files:
        raise ValueError("No original physical-count CSV files found")
    raw = index([row for path in count_files for row in read_csv(path)])
    gold_counts = index(tables["Counts"])
    reconciliations = index(tables["Reconciliation"])
    if set(raw) != set(gold_counts):
        raise ValueError("Raw counts and Gold counts have different identities")
    completed = {key for key, row in gold_counts.items() if row["count_status"] == "COMPLETED"}
    if completed != set(reconciliations):
        raise ValueError("Reconciliation must cover exactly the completed counts")

    # Prove that the supplemental timestamps belong to these exported counts.
    for key, row in gold_counts.items():
        original = raw[key]
        if any(row[field] != original[field] for field in ("store_id", "sku", "count_status")):
            raise ValueError("Raw/Gold count identity or status mismatch")
        stamp = datetime.fromisoformat(original["counted_at"])
        if stamp.strftime("%Y%m%d") != row["date_key"]:
            raise ValueError("Raw/Gold count date mismatch")

    report = {
        "schema_version": 1, "source_system": SOURCE, "dataset_id": dataset_id,
        "dataset_identity_kind": "operator-supplied; not an original pipeline run ID",
        "source_schema": manifest["source_schema"], "source_offset_assumption": offset,
        "priority_policy": "operator-selected constant: " + priority,
        "manifest_sha256": fingerprint(manifest_path),
        "reconciliation_sha256": fingerprint(export_dir / "Reconciliation.csv"),
        "counts_sha256": fingerprint(export_dir / "Counts.csv"),
        "raw_count_files": [{"file": str(path.relative_to(counts_dir)), "sha256": fingerprint(path)} for path in count_files],
        "source_rows": len(reconciliations), "skipped_nonshortages": 0,
        "excluded_by_limit": 0, "records": [], "status": "prepared",
    }
    candidates = []
    for key, row in sorted(reconciliations.items()):
        try:
            original = raw[key]
            count = gold_counts[key]
            for field in ("store_id", "sku", "date_key"):
                if row[field] != count[field]:
                    raise ValueError("Reconciliation/count identity mismatch")
            expected = quantity(row["expected_system_qty"])
            counted = quantity(row["counted_qty"])
            baseline = quantity(row["baseline_system_qty"])
            sales = quantity(row["sales_since_snapshot_qty"])
            variance = counted - expected
            if expected != baseline - sales or variance != int(row["variance_qty"]):
                raise ValueError("Pre-correction stock arithmetic mismatch")
            if counted != quantity(original["counted_qty"]):
                raise ValueError("Raw/Gold counted quantity mismatch")
            status = "SHORTAGE" if variance < 0 else "OVERAGE" if variance > 0 else "MATCH"
            if row["variance_status"] != status:
                raise ValueError("Variance status mismatch")
            observed = observed_time(original["counted_at"], offset)
            if variance >= 0:
                report["skipped_nonshortages"] += 1
                continue
            payload = {
                "sourceSystem": SOURCE, "sourceRunId": dataset_id,
                "reconciliationId": key, "storeId": identifier(row["store_id"]),
                "sku": identifier(row["sku"]), "expectedQuantity": expected,
                "countedQuantity": counted, "observedAt": observed, "priority": priority,
                "description": (
                    f"Imported Phase 1 observed shortage: {abs(variance)} units. "
                    f"Expected before correction = baseline {baseline} - recorded sales {sales} = {expected}. "
                    f"Original count: {counted}. Cause is not determined. "
                    f"Dataset identity is operator-supplied; naive simulation timestamps use {offset}. "
                    "Priority is an import setting, not a model prediction."
                ),
            }
            candidates.append(payload)
        except (ValueError, KeyError, TypeError):
            # Do not put arbitrary source content (or credentials) into reports.
            report["records"].append({"reconciliation_id": key, "status": "invalid", "reason": "Source record failed identity, quantity, date or arithmetic validation"})
    if limit is not None:
        report["excluded_by_limit"] = max(0, len(candidates) - limit)
        candidates = candidates[:limit]
    for payload in candidates:
        report["records"].append({"reconciliation_id": payload["reconciliationId"], "status": "pending", "payload": payload})
    return report


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward Basic credentials to a different location.
        return None


class ApiClient:
    def __init__(self, base_url, username, password):
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
            raise ValueError("Use a plain API origin without credentials, path or query")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")):
            raise ValueError("HTTP credentials are allowed only on loopback; otherwise use HTTPS")
        if not parsed.hostname:
            raise ValueError("API host is required")
        self.base = base_url.rstrip("/")
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        self.authorization = "Basic " + token
        self.opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method, path, body=None, csrf=None):
        headers = {"Authorization": self.authorization, "Accept": "application/json"}
        if csrf:
            headers[csrf["headerName"]] = csrf["token"]
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            response = self.opener.open(req, timeout=20)
        except urllib.error.HTTPError as error:
            return error.code, None
        with response:
            data = response.read()
            return response.status, json.loads(data) if data else None

    def create(self, payload):
        status, csrf = self.request("GET", "/csrf")
        if status != 200:
            return status, None
        return self.request("POST", "/investigations", payload, csrf)


def save_report(report, path):
    report["counts"] = dict(Counter(record["status"] for record in report["records"]))
    report["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def execute(report, path, client=None):
    """Checkpoint before and after every write; never retry an uncertain POST."""
    report["mode"] = "apply" if client else "dry-run"
    save_report(report, path)
    for record in report["records"]:
        if record["status"] != "pending":
            continue
        if client is None:
            record["status"] = "would_create"
            continue
        record["status"] = "in_flight"
        save_report(report, path)
        try:
            status, result = client.create(record["payload"])
            record["http_status"] = status
            if status == 201:
                record["status"] = "created"
                record["investigation_id"] = result["id"]
            elif status == 409:
                record["status"] = "duplicate_reference"
                record["reason"] = "Source reference already exists; not proof that its payload is identical. No update performed."
            else:
                record["status"] = "uncertain" if status >= 500 else "failed"
                # Stop on permission, server or transport failures; preserve pending rows.
                save_report(report, path)
                break
        except (Exception, KeyboardInterrupt):
            record["status"] = "uncertain"
            record["reason"] = "Response unavailable; inspect server state before rerunning with the same dataset ID"
            save_report(report, path)
            break
        save_report(report, path)
    failed = any(record["status"] in ("invalid", "failed", "uncertain", "in_flight", "pending") for record in report["records"])
    report["status"] = "needs_attention" if failed else "completed"
    save_report(report, path)
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-dir", type=Path, required=True)
    parser.add_argument("--counts-dir", type=Path, required=True)
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--source-offset", required=True, help="Interpret naive simulation times, e.g. +00:00; not inferred from store location")
    parser.add_argument("--priority", choices=["LOW", "MEDIUM", "HIGH"], default="MEDIUM")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--report", type=Path, required=True, help="New report file; never overwrite an earlier audit")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--base-url")
    parser.add_argument("--username", default="manager-1")
    args = parser.parse_args()
    if args.report.exists():
        parser.error("Report already exists; choose a new report path")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    try:
        report = prepare(args.export_dir, args.counts_dir, args.dataset_id, args.source_offset, args.priority, args.limit)
        client = None
        if args.apply:
            if not args.base_url:
                parser.error("--apply requires --base-url")
            password = os.environ.get("INVESTIGATION_PASSWORD") or getpass.getpass("Manager password: ")
            client = ApiClient(args.base_url, args.username, password)
        code = execute(report, args.report, client)
    except (ValueError, KeyError, OSError) as error:
        # Safe summary rather than echoing data or authentication details.
        save_report({"status": "preflight_failed", "error_type": type(error).__name__, "records": []}, args.report)
        print("Preflight failed. Check export hashes, count coverage, dataset ID and source offset.")
        return 1
    print(json.dumps({"status": report["status"], "mode": report["mode"], "counts": report["counts"], "report": str(args.report)}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
