"""Real saved-batch acceptance in an isolated local API/browser stack."""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
from playwright.sync_api import sync_playwright, expect
import container_smoke as stack
import import_phase2 as importer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analytics-root", type=Path, required=True)
    args = parser.parse_args()
    report = importer.prepare(args.analytics_root)
    output = stack.ROOT / "target/phase2-context-review"
    output.mkdir(parents=True, exist_ok=True)
    stack.COMPOSE_FILES.extend(["compose.scale.yaml", "compose.messaging.yaml"])
    stack.ENVIRONMENT.update({"PROXY_HOST_PORT": "0", "RABBIT_MANAGEMENT_PORT": "0", "RABBIT_PASSWORD": secrets.token_urlsafe(32)})
    try:
        stack.compose("up", "-d", "--no-build")
        stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "240", "api", "api2", "postgres", "rabbit", "proxy")
        port = stack.compose("port", "proxy", "8080").rsplit(":", 1)[1]
        base = "http://127.0.0.1:" + port
        api = importer.ApiClient(base, "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
        assert importer.execute(report, output / "attached.json", api) == 0
        assert report["counts"] == {"attached": 3}
        repeated = copy.deepcopy(report)
        assert importer.execute(repeated, output / "repeated.json", api) == 0
        assert repeated["counts"] == {"already_attached": 3}
        manager = stack.Client(base, "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
        assert len(manager.request("GET", "/investigations")["items"]) == 3
        item = report["records"][0]
        parent = "/investigations/" + item["investigation_id"]
        view = manager.request("GET", parent + "/analytics-context")
        assert view["snapshot"]["data"] == item["context"]
        assert manager.request("GET", parent)["priority"] == "MEDIUM"
        altered = copy.deepcopy(item["context"])
        altered["runId"] = "unrelated-phase1"
        manager.request("POST", parent + "/analytics-context", altered, expected=400)
        manager.request("POST", parent + "/assignment", {"assignee": "associate-1"})
        outsider = stack.Client(base, "associate-2", stack.ENVIRONMENT["ASSOCIATE_TWO_PASSWORD"])
        outsider.request("GET", parent + "/analytics-context", expected=403)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base)
            page.locator('#login-form [name="username"]').fill("associate-1")
            page.locator('#login-form [name="password"]').fill(stack.ENVIRONMENT["ASSOCIATE_ONE_PASSWORD"])
            page.get_by_role("button", name="Open workspace").click()
            payload = item["payload"]
            page.get_by_role("button", name=f"View {payload['sku']} at {payload['storeId']}", exact=True).click()
            expect(page.locator("#analytics-content")).to_be_visible()
            expect(page.locator("#analytics-days tr")).to_have_count(14)
            expect(page.locator("#analytics-facts")).to_contain_text(report["run_id"])
            expect(page.locator("#analytics-risk")).to_contain_text(item["context"]["risk"]["riskClass"])
            page.locator("#analytics-title").scroll_into_view_if_needed()
            page.screenshot(path=str(output / "context-desktop.png"), full_page=True)
            page.locator("#analytics-review-date").fill("2027-03-01")
            page.get_by_role("button", name="Review snapshot", exact=True).click()
            expect(page.locator("#analytics-risk")).to_contain_text("EXPIRED")
            expect(page.locator("#analytics-forecast")).to_contain_text("EXPIRED")
            page.locator("#analytics-review-date").fill("2027-01-26")
            page.get_by_role("button", name="Review snapshot", exact=True).click()
            expect(page.locator("#analytics-content")).not_to_be_visible()
            expect(page.locator("#analytics-message")).to_contain_text("No prediction snapshot")
            page.locator("#analytics-review-date").fill("2027-01-27")
            page.get_by_role("button", name="Review snapshot", exact=True).click()
            expect(page.locator("#analytics-content")).to_be_visible()
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#analytics-title").scroll_into_view_if_needed()
            assert page.locator("#detail-dialog").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            page.screenshot(path=str(output / "context-mobile.png"), full_page=True)
            page.route("**/analytics-context*", lambda route: route.abort())
            page.get_by_role("button", name="Review snapshot", exact=True).click()
            expect(page.locator("#analytics-content")).not_to_be_visible()
            expect(page.locator("#analytics-message")).to_contain_text("temporarily unavailable")
            expect(page.locator("#detail-expected")).to_have_text(str(payload["expectedQuantity"]))
            assert not errors, errors
            browser.close()
        result = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(),
                      environment="local disposable Docker and Chromium; no cloud",
                      run_id=report["run_id"], as_of=report["as_of"],
                      risk_rows_validated=report["risk_rows_validated"], forecast_rows_validated=report["forecast_rows_validated"],
                      imported_and_enriched=3, exact_rerun_no_duplicates=True,
                      source_predictions_match_api=True, unrelated_run_rejected=True,
                      ownership_enforced=True, priority_unchanged=True,
                      browser_risk_and_14_day_forecast=True, expired_context_flagged=True,
                      future_snapshot_hidden=True, optional_read_failure_preserves_evidence=True,
                      mobile_no_overflow=True, uncaught_browser_errors=0)
        (stack.ROOT / "evidence/phase2-context-acceptance.json").write_text(json.dumps(result, indent=2) + "\n")
        print("PASS: same-run enrichment, exact rerun, ownership, historical review, expiry, forecast display and read failure")
    finally:
        stack.compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
