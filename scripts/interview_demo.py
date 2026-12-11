"""A narrated local demonstration; use --auto to rehearse without pauses.

Build the local image first. This creates its own disposable Compose project,
generates temporary passwords, and removes only its own containers and volumes.
It never calls AWS or sends an external notification.
"""

import argparse
from datetime import datetime, timezone
import json
import secrets
import time

import container_smoke as stack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auto", action="store_true", help="Run without presentation pauses")
    arguments = parser.parse_args()
    stack.COMPOSE_FILES.extend(["compose.scale.yaml", "compose.messaging.yaml"])
    stack.ENVIRONMENT.update({"PROXY_HOST_PORT": "0", "RABBIT_MANAGEMENT_PORT": "0",
                              "RABBIT_PASSWORD": secrets.token_urlsafe(32)})

    def show(title, explanation, result):
        print("\n" + title + "\n" + explanation, flush=True)
        print(json.dumps(result, indent=2), flush=True)
        if not arguments.auto:
            input("Press Enter when ready to continue...")

    try:
        print("Preparing disposable local stack. Startup is outside the five-minute presentation.", flush=True)
        stack.compose("up", "-d", "--no-build")
        stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "180",
                      "api", "api2", "proxy", "postgres", "rabbit")
        port = stack.compose("port", "proxy", "8080").rsplit(":", 1)[1]
        base = "http://127.0.0.1:" + port
        manager = stack.Client(base, "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
        associate = stack.Client(base, "associate-1", stack.ENVIRONMENT["ASSOCIATE_ONE_PASSWORD"])
        other = stack.Client(base, "associate-2", stack.ENVIRONMENT["ASSOCIATE_TWO_PASSWORD"])
        print("Ready. All requests use the local Nginx endpoint: " + base, flush=True)
        if not arguments.auto:
            input("Start your five-minute presentation, then press Enter...")

        ticket = manager.request("POST", "/investigations", {
            "sourceSystem": "interview-demo", "sourceRunId": stack.PROJECT,
            "reconciliationId": "count-1", "storeId": "ST-0001", "sku": "SKU-00001",
            "expectedQuantity": 92, "countedQuantity": 89,
            "observedAt": "2026-01-21T10:00:00Z", "priority": "HIGH",
            "description": "Three units missing; cause has not been established."}, expected=201)
        path = "/investigations/" + ticket["id"]
        assert ticket["varianceQuantity"] == -3 and ticket["status"] == "OPEN"
        show("1. Preserve the discrepancy", "92 expected minus a physical count of 89 gives a variance of -3.",
             {key: ticket[key] for key in ["id", "status", "expectedQuantity", "countedQuantity", "varianceQuantity"]})

        assigned = manager.request("POST", path + "/assignment", {"assignee": "associate-1"})
        other.request("GET", path, expected=403)
        show("2. Assign responsibility", "A different associate is denied access; permissions are enforced by the server.",
             {"assignee": assigned["assignee"], "unassigned_associate_http_status": 403})

        associate.request("POST", path + "/start", {})
        associate.request("POST", path + "/comments", {"text": "Recount confirms 89; cause remains unknown."}, expected=204)
        resolved = associate.request("POST", path + "/resolution", {"resolution": "Count confirmed; discrepancy documented."})
        assert resolved["status"] == "RESOLVED" and resolved["varianceQuantity"] == -3
        show("3. Complete the investigation", "Resolution closes the workflow. It does not rewrite inventory or prove theft.",
             {"status": resolved["status"], "preserved_variance": resolved["varianceQuantity"]})

        history = manager.request("GET", path + "/history")
        assert [event["eventType"] for event in history] == ["ASSIGNED", "STARTED", "COMMENTED", "RESOLVED"]
        assert [event["actor"] for event in history] == ["manager-1"] + ["associate-1"] * 3
        show("4. Explain the history", "Actors come from authenticated identities, not a client-supplied name.", history)

        receipt = None
        for _ in range(90):
            receipts = manager.request("GET", "/operations/notifications")
            receipt = next((row for row in receipts if row["investigation_id"] == ticket["id"]), None)
            if receipt:
                break
            time.sleep(1)
        assert receipt is not None, "The worker did not record a notification receipt"
        show("5. Show asynchronous completion", "A receipt proves the simulated worker action completed. No email was sent.", receipt)

        (stack.ROOT / "evidence/interview-demo.json").write_text(json.dumps({
            "checked_at": datetime.now(timezone.utc).isoformat(), "environment": "local disposable Docker stack",
            "create_assign_start_comment_resolve": True, "ownership_denial": True,
            "variance_preserved": True, "authenticated_history": True,
            "notification_receipt": True, "external_messages_sent": 0}, indent=2) + "\n")
        print("Demonstration passed. Explain the outbox, duplicate handling and remaining limitations.", flush=True)
    finally:
        stack.compose("down", "--volumes", "--remove-orphans")
        print("Disposable demo stack removed.", flush=True)


if __name__ == "__main__":
    main()
