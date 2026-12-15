"""Exercise the real browser UI against a disposable local Docker stack.

Install Playwright and its Chromium browser first. Screenshots go to target/.
No AWS access, stored browser credentials or external notifications are used.
"""

import json
import secrets
from playwright.sync_api import sync_playwright, expect
import container_smoke as stack


def main():
    stack.COMPOSE_FILES.extend(["compose.scale.yaml", "compose.messaging.yaml"])
    stack.ENVIRONMENT.update({"PROXY_HOST_PORT": "0", "RABBIT_MANAGEMENT_PORT": "0",
                              "RABBIT_PASSWORD": secrets.token_urlsafe(32)})
    try:
        stack.compose("up", "-d", "--no-build")
        stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "180",
                      "api", "api2", "postgres", "rabbit", "proxy")
        port = stack.compose("port", "proxy", "8080").rsplit(":", 1)[1]
        base = "http://127.0.0.1:" + port
        output = stack.ROOT / "target/browser-review"
        output.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base)
            page.screenshot(path=str(output / "sign-in.png"), full_page=True)

            def login(username, password):
                page.locator('#login-form [name="username"]').fill(username)
                page.locator('#login-form [name="password"]').fill(password)
                page.get_by_role("button", name="Open workspace").click()

            login("manager-1", "incorrect-password")
            expect(page.locator("#login-error")).to_be_visible()
            login("manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
            expect(page.locator("#workspace")).to_be_visible()
            expect(page.locator("#list-message")).to_contain_text("No investigations")
            page.get_by_role("button", name="New investigation", exact=True).click()
            page.get_by_role("button", name="Fill sample values").click()
            # A note that looks like HTML must remain inert text.
            note = '<img src=x onerror="window.untrustedExecuted=true"> Recount requested.'
            page.locator('#create-form [name="description"]').fill(note)
            page.locator('#create-form [name="countedQuantity"]').fill("92")
            page.get_by_role("button", name="Create investigation", exact=True).click()
            expect(page.locator("#create-error")).to_contain_text("counts agree")
            page.locator('#create-form [name="countedQuantity"]').fill("89")
            page.get_by_role("button", name="Create investigation", exact=True).click()
            expect(page.locator("#create-dialog")).not_to_be_visible()
            expect(page.locator("#investigation-rows tr")).to_have_count(1)
            page.get_by_role("button", name="View SKU-00001 at ST-0001").click()
            expect(page.locator("#detail-description")).to_have_text(note)
            assert page.evaluate("window.untrustedExecuted === undefined")
            assert page.locator("#detail-description img").count() == 0
            # Default-disabled provider must leave the case usable. Render success is a UI fixture,
            # not a claim of a live provider call (the Java tests cover the HTTP adapter).
            page.locator("#ai-generate").click()
            expect(page.locator("#ai-error")).to_contain_text("unavailable")
            expect(page.locator("#detail-variance")).to_have_text("-3")
            draft = {"status": "AI_ASSISTED_DRAFT", "generatedAt": "2026-12-14T12:00:00Z",
                     "facts": [{"reference": "COUNT", "text": "Expected 92, counted 89, variance -3 units."}],
                     "suggestedChecks": [{"text": "Consider verifying the count.", "references": ["COUNT"]}]}
            page.route("**/ai-briefing", lambda route: route.fulfill(json=draft))
            page.locator("#ai-generate").click()
            expect(page.locator("#ai-result")).to_contain_text("[COUNT]")
            page.locator("#ai-section").scroll_into_view_if_needed()
            page.screenshot(path=str(output / "ai-draft-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=str(output / "ai-draft-mobile.png"), full_page=True)
            assert page.locator("#detail-dialog").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            page.set_viewport_size({"width": 1440, "height": 1000})
            page.unroute("**/ai-briefing")
            page.locator("#ai-generate").click()
            expect(page.locator("#ai-error")).to_contain_text("unavailable")
            expect(page.locator("#ai-result")).to_be_empty()
            page.locator('#assignment-form [name="assignee"]').fill("associate-1")
            page.get_by_role("button", name="Assign", exact=True).click()
            expect(page.get_by_role("button", name="Start investigation", exact=True)).to_be_visible()
            page.get_by_role("button", name="Close investigation details").click()
            page.screenshot(path=str(output / "queue.png"), full_page=True)

            # Filtering and error states must not pretend the old queue is current.
            page.locator('#filters [name="storeId"]').fill("ST-NONE")
            page.get_by_role("button", name="Apply filters").click()
            expect(page.locator("#list-message")).to_contain_text("No investigations")
            page.get_by_role("button", name="Reset", exact=True).click()
            expect(page.locator("#investigation-rows tr")).to_have_count(1)
            page.route("**/investigations?*", lambda route: route.abort())
            page.get_by_role("button", name="Refresh", exact=True).click()
            expect(page.locator("#notice")).to_contain_text("Cannot reach")
            expect(page.locator("#investigation-table")).not_to_be_visible()
            page.unroute("**/investigations?*")
            page.get_by_role("button", name="Refresh", exact=True).click()
            expect(page.locator("#investigation-rows tr")).to_have_count(1)
            page.get_by_role("button", name="Sign out", exact=True).click()

            login("associate-2", stack.ENVIRONMENT["ASSOCIATE_TWO_PASSWORD"])
            expect(page.locator("#list-message")).to_contain_text("No investigations")
            expect(page.locator("#new-investigation")).not_to_be_visible()
            expect(page.locator("#nav-notifications")).not_to_be_visible()
            page.get_by_role("button", name="Sign out", exact=True).click()

            login("associate-1", stack.ENVIRONMENT["ASSOCIATE_ONE_PASSWORD"])
            expect(page.locator("#investigation-rows tr")).to_have_count(1)
            page.get_by_role("button", name="View SKU-00001 at ST-0001").click()
            expect(page.locator("#ai-section")).not_to_be_visible()
            expect(page.locator("#assignment-form")).not_to_be_visible()
            page.get_by_role("button", name="Start investigation", exact=True).click()
            expect(page.locator("#detail-status")).to_have_text("In progress")
            page.locator('#comment-form [name="text"]').fill("Physical recount confirms 89 units.")
            page.get_by_role("button", name="Add note", exact=True).click()
            expect(page.locator("#history-list")).to_contain_text("Physical recount confirms 89 units.")
            page.locator('#resolution-form [name="resolution"]').fill("Discrepancy documented; cause remains unknown.")
            page.get_by_role("button", name="Resolve investigation", exact=True).click()
            expect(page.locator("#detail-status")).to_have_text("Resolved")
            expect(page.locator("#detail-variance")).to_have_text("-3")
            expect(page.locator("#workflow-section")).not_to_be_visible()
            page.screenshot(path=str(output / "resolved-detail.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=str(output / "mobile-detail.png"), full_page=True)
            assert page.locator("#detail-dialog").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            page.get_by_role("button", name="Close investigation details").click()
            page.screenshot(path=str(output / "mobile-queue.png"), full_page=True)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert page.evaluate("localStorage.length === 0 && sessionStorage.length === 0")
            page.reload()
            expect(page.locator("#login-view")).to_be_visible()
            page.set_viewport_size({"width": 1440, "height": 1000})
            login("manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
            page.get_by_role("button", name="Notification activity", exact=True).click()
            for _ in range(30):
                if page.locator("#receipt-list").get_by_text("Simulated notification recorded", exact=True).count():
                    break
                page.wait_for_timeout(1000)
                page.get_by_role("button", name="Refresh activity").click()
            expect(page.locator("#receipt-list")).to_contain_text("Simulated notification recorded")
            page.screenshot(path=str(output / "notifications.png"), full_page=True)
            assert not errors, errors
            browser.close()
        (stack.ROOT / "evidence/browser-smoke.json").write_text(json.dumps({
            "environment": "local Chromium and disposable Docker stack", "manager_create_assign": True,
            "associate_scope_and_resolve": True, "history_and_variance": True, "notification_receipt": True,
            "invalid_login_and_equal_counts": True, "filters_and_network_failure": True,
            "untrusted_notes_rendered_as_text": True, "credentials_not_in_browser_storage": True,
            "reload_requires_sign_in": True, "mobile_no_page_overflow": True,
            "ai_disabled_failure_preserves_evidence": True, "ai_success_rendering_fixture_only": True,
            "ai_failure_clears_previous_draft": True, "ai_manager_only_ui": True,
            "uncaught_browser_errors": 0}, indent=2) + "\n")
        print("PASS: browser workflow, permissions, errors, safe text rendering and mobile layout", flush=True)
    finally:
        stack.compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
