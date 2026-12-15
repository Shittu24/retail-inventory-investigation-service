"""Contract and failure tests: no credentials, Docker or cloud needed."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import import_phase1 as importer


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.export = self.root / "export"
        self.raw = self.root / "counts"
        self.export.mkdir()
        self.raw.mkdir()
        self.count = dict(count_id="CNT-1", date_key="20260101", store_id="ST-1", sku="SKU-1", count_status="COMPLETED")
        self.reconciliation = dict(count_id="CNT-1", date_key="20260101", store_id="ST-1", sku="SKU-1", baseline_system_qty="100", sales_since_snapshot_qty="8", expected_system_qty="92", counted_qty="89", variance_qty="-3", variance_status="SHORTAGE")
        self.original = dict(count_id="CNT-1", store_id="ST-1", sku="SKU-1", count_status="COMPLETED", counted_qty="89", counted_at="2026-01-01T22:00:00")
        self.write()

    def write(self):
        files = {}
        for directory, name, row in [(self.export, "Counts", self.count), (self.export, "Reconciliation", self.reconciliation), (self.raw, "counts", self.original)]:
            path = directory / (name + ".csv")
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=row.keys())
                writer.writeheader()
                writer.writerow(row)
            files[name] = {"sha256": importer.fingerprint(path), "rows": 1}
        (self.export / "manifest.json").write_text(json.dumps({"source_schema": "test.gold", "files": files}))

    def prepare(self):
        return importer.prepare(self.export, self.raw, "dataset-1", "+00:00")

    def test_preserves_precorrection_and_explicit_offset(self):
        payload = self.prepare()["records"][0]["payload"]
        self.assertEqual((payload["expectedQuantity"], payload["countedQuantity"]), (92, 89))
        self.assertEqual(payload["observedAt"], "2026-01-01T22:00:00+00:00")
        self.assertEqual(payload["sourceRunId"], "dataset-1")

    def test_changed_export_hash_fails_closed(self):
        with (self.export / "Counts.csv").open("a") as stream:
            stream.write("\n")
        with self.assertRaises(ValueError):
            self.prepare()

    def test_mismatched_timestamp_source_rejected(self):
        self.original["sku"] = "OTHER"
        self.write()
        with self.assertRaises(ValueError):
            self.prepare()

    def test_corrected_expected_cannot_hide_shortage(self):
        self.reconciliation.update(expected_system_qty="89", variance_qty="0", variance_status="MATCH")
        self.write()
        self.assertEqual(self.prepare()["records"][0]["status"], "invalid")

    def test_nonshortages_are_not_imported(self):
        self.reconciliation.update(counted_qty="92", variance_qty="0", variance_status="MATCH")
        self.original["counted_qty"] = "92"
        self.write()
        self.assertEqual(self.prepare()["skipped_nonshortages"], 1)

    def test_raw_count_quantity_must_match(self):
        self.original["counted_qty"] = "88"
        self.write()
        self.assertEqual(self.prepare()["records"][0]["status"], "invalid")

    def test_duplicate_source_count_fails_closed(self):
        path = self.raw / "counts.csv"
        with path.open("a") as stream:
            stream.write(path.read_text().splitlines()[1] + "\n")
        with self.assertRaises(ValueError):
            self.prepare()

    def test_dry_run_has_no_client_and_reports_preview(self):
        report = self.prepare()
        self.assertEqual(importer.execute(report, self.root / "report.json"), 0)
        self.assertEqual(report["counts"], {"would_create": 1})

    def test_duplicate_is_reported_without_claiming_identical_payload(self):
        class Client:
            def create(self, payload):
                return 409, None
        report = self.prepare()
        importer.execute(report, self.root / "report.json", Client())
        self.assertEqual(report["counts"], {"duplicate_reference": 1})

    def test_uncertain_write_is_not_retried_and_pending_rows_remain(self):
        class Client:
            calls = 0
            def create(self, payload):
                self.calls += 1
                raise TimeoutError("Do not leak transport detail")
        report = self.prepare()
        report["records"].append(dict(report["records"][0]))
        client = Client()
        self.assertEqual(importer.execute(report, self.root / "report.json", client), 1)
        self.assertEqual(client.calls, 1)
        self.assertEqual(report["counts"], {"uncertain": 1, "pending": 1})

    def test_remote_cleartext_credentials_rejected(self):
        with self.assertRaises(ValueError):
            importer.ApiClient("http://example.com", "user", "password")


if __name__ == "__main__":
    unittest.main()
