"""Small prediction-contract and recovery tests without cloud/model dependencies."""
from datetime import date, timedelta
import tempfile
from pathlib import Path
import unittest
import import_phase2 as importer


class ContextImportTests(unittest.TestCase):
    def setUp(self):
        self.origin = date(2027, 1, 27)
        common = dict(run_id="same-run", as_of=str(self.origin), positions=1,
                      history_sha256="a" * 64, model_sha256="b" * 64,
                      training_labels_end="2026-12-02", status="passed", future_actuals_required=False)
        self.rm = dict(common, kind="risk", horizon=28, rows=1)
        self.fm = dict(common, kind="forecast", horizon=14, rows=14)
        self.risk = [dict(run_id="same-run", as_of=str(self.origin), store_id="ST-1", sku="SKU-1",
                          model_version="b" * 64, target_start="2027-01-28", target_end="2027-02-24",
                          p_low=0.1, p_medium=0.2, p_high=0.7, risk_class="HIGH")]
        self.forecast = [dict(run_id="same-run", as_of=str(self.origin), store_id="ST-1", sku="SKU-1",
                              model_version="b" * 64, horizon=h, target_date=str(self.origin + timedelta(days=h)),
                              predicted_units=3.25) for h in range(1, 15)]

    def validate(self):
        return importer.validate_batches(self.rm, self.fm, self.risk, self.forecast)

    def test_matching_batches_preserve_fractional_forecasts(self):
        risk, forecast = self.validate()
        self.assertEqual(forecast["ST-1", "SKU-1"][0]["predicted_units"], 3.25)

    def test_cross_run_join_rejected(self):
        self.fm["run_id"] = "different-run"
        with self.assertRaises(ValueError): self.validate()

    def test_future_training_rejected(self):
        self.rm["training_labels_end"] = "2027-02-01"
        with self.assertRaises(ValueError): self.validate()

    def test_probability_sum_and_class_checked(self):
        self.risk[0]["p_high"] = 0.5
        with self.assertRaises(ValueError): self.validate()
        self.risk[0]["p_high"] = 0.7
        self.risk[0]["risk_class"] = "LOW"
        with self.assertRaises(ValueError): self.validate()

    def test_missing_or_duplicate_day_rejected(self):
        self.forecast[-1] = dict(self.forecast[0])
        with self.assertRaises(ValueError): self.validate()

    def test_nonfinite_prediction_rejected(self):
        self.forecast[0]["predicted_units"] = float("nan")
        with self.assertRaises(ValueError): self.validate()

    def test_no_counts_means_unknown_not_low(self):
        result = importer.risk_context(self.risk[0], 0, "b" * 64)
        self.assertEqual(result["coverage"], "UNKNOWN")
        self.assertIsNone(result["riskClass"])
        self.assertIsNone(result["pHigh"])

    def test_partial_write_preserves_parent_id_and_is_not_retried(self):
        class Client:
            posts = 0
            def create(self, payload): return 201, {"id": "saved-parent"}
            def request(self, method, path, *args):
                if method == "GET": return 200, {"headerName": "X-CSRF-TOKEN", "token": "test"}
                self.posts += 1
                raise TimeoutError()
        report = {"records": [{"status": "pending", "payload": {}, "context": {}}]}
        client = Client()
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(importer.execute(report, Path(folder) / "report.json", client), 1)
        self.assertEqual(report["records"][0]["investigation_id"], "saved-parent")
        self.assertEqual(client.posts, 1)
        self.assertEqual(report["records"][0]["status"], "needs_review")


if __name__ == "__main__":
    unittest.main()
