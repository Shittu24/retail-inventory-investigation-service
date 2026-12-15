"""Verify real local Phase 1 exports against an isolated API/browser stack.

Pass --export-dir and --counts-dir from the analytics repository. No cloud used.
Only three shortages are submitted; the full source export is validated first.
"""
import argparse
from datetime import datetime, timezone
import json
import secrets
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

import container_smoke as stack
import import_phase1 as importer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-dir", type=Path, required=True)
    parser.add_argument("--counts-dir", type=Path, required=True)
    args = parser.parse_args()
    output = stack.ROOT / "target/phase1-import-review"
    output.mkdir(parents=True, exist_ok=True)
    dataset = "phase1-20260101-20260121-v1"
    def prepare():
        return importer.prepare(args.export_dir, args.counts_dir, dataset, "+00:00", limit=3)
    prepared = prepare()
    assert len(prepared["records"]) == 3
    stack.COMPOSE_FILES.extend(["compose.scale.yaml", "compose.messaging.yaml"])
    stack.ENVIRONMENT.update({"PROXY_HOST_PORT": "0", "RABBIT_MANAGEMENT_PORT": "0", "RABBIT_PASSWORD": secrets.token_urlsafe(32)})
    try:
        stack.compose("up", "-d", "--no-build")
        stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "240", "api", "api2", "postgres", "rabbit", "proxy")
        port = stack.compose("port", "proxy", "8080").rsplit(":", 1)[1]
        base = "http://127.0.0.1:" + port
        api = importer.ApiClient(base, "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
        assert importer.execute(prepared, output / "created.json", api) == 0
        assert prepared["counts"] == {"created": 3}
        repeated = prepare()
        assert importer.execute(repeated, output / "repeated.json", api) == 0
        assert repeated["counts"] == {"duplicate_reference": 3}
        manager = stack.Client(base, "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
        assert len(manager.request("GET", "/investigations")["items"]) == 3
        first = prepared["records"][0]
        path = "/investigations/" + first["investigation_id"]
        saved = manager.request("GET", path)
        payload = first["payload"]
        for key in ("storeId", "sku", "sourceSystem", "sourceRunId", "reconciliationId", "expectedQuantity", "countedQuantity"):
            assert saved[key] == payload[key]
        assert datetime.fromisoformat(saved["observedAt"]) == datetime.fromisoformat(payload["observedAt"])

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            page.goto(base)
            page.locator('#login-form [name="username"]').fill("manager-1")
            page.locator('#login-form [name="password"]').fill(stack.ENVIRONMENT["MANAGER_PASSWORD"])
            page.get_by_role("button", name="Open workspace").click()
            expect(page.locator("#investigation-rows tr")).to_have_count(3)
            page.get_by_role("button", name=f"View {payload['sku']} at {payload['storeId']}", exact=True).click()
            expect(page.locator("#source-evidence-note")).to_contain_text("balance before count correction")
            expect(page.locator("#source-evidence-facts")).to_contain_text(payload["reconciliationId"])
            expect(page.locator("#source-evidence-facts")).to_contain_text(dataset)
            expect(page.locator("#detail-expected")).to_have_text(str(payload["expectedQuantity"]))
            page.locator('#assignment-form [name="assignee"]').fill("associate-1")
            page.get_by_role("button", name="Assign", exact=True).click()
            expect(page.get_by_role("button", name="Start investigation", exact=True)).to_be_visible()
            page.screenshot(path=str(output / "imported-evidence-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=str(output / "imported-evidence-mobile.png"), full_page=True)
            browser.close()

        other = stack.Client(base, "associate-2", stack.ENVIRONMENT["ASSOCIATE_TWO_PASSWORD"])
        other.request("GET", path, expected=403)
        associate = stack.Client(base, "associate-1", stack.ENVIRONMENT["ASSOCIATE_ONE_PASSWORD"])
        associate.request("POST", path + "/start", {})
        associate.request("POST", path + "/comments", {"text": "Reviewed imported Phase 1 count evidence."}, expected=204)
        result = associate.request("POST", path + "/resolution", {"resolution": "Observed shortage documented; cause unknown."})
        assert result["varianceQuantity"] == payload["countedQuantity"] - payload["expectedQuantity"]
        assert result["status"] == "RESOLVED"
        history = manager.request("GET", path + "/history")
        assert [row["eventType"] for row in history] == ["ASSIGNED", "STARTED", "COMMENTED", "RESOLVED"]
        for _ in range(60):
            receipts = manager.request("GET", "/operations/notifications")
            if any(row["investigation_id"] == first["investigation_id"] for row in receipts):
                break
            time.sleep(1)
        else:
            raise AssertionError("No notification receipt")
        evidence = {
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "environment": "disposable local Docker, two APIs, PostgreSQL, RabbitMQ, Chromium",
            "source_reconciliation_sha256": prepared["reconciliation_sha256"],
            "validated_source_rows": prepared["source_rows"], "imported": 3, "duplicate_references_on_rerun": 3,
            "original_evidence_matches": True, "source_evidence_browser": True, "mobile_no_overflow": True,
            "assign_start_comment_resolve": True, "ownership_denial": True, "history_and_receipt": True,
            "source_offset_assumption": "+00:00", "phase2_enrichment": "not implemented",
        }
        (stack.ROOT / "evidence/phase1-import-acceptance.json").write_text(json.dumps(evidence, indent=2) + "\n")
        print("PASS: real export import, duplicate rerun, browser evidence, ownership, workflow, history and receipt")
    finally:
        stack.compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
