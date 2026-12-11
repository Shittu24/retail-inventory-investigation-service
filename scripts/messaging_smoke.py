"""Exercise broker outages, worker downtime, duplicate delivery and dead letters."""

import json
import secrets
import time
import urllib.error
import container_smoke as stack

stack.COMPOSE_FILES.extend(["compose.scale.yaml", "compose.messaging.yaml"])
stack.ENVIRONMENT.update({"PROXY_HOST_PORT": "0", "RABBIT_MANAGEMENT_PORT": "0",
                          "RABBIT_PASSWORD": secrets.token_urlsafe(24)})


def wait_for(check, description, seconds=120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except (AssertionError, urllib.error.URLError, TimeoutError):
            pass
        time.sleep(1)
    raise AssertionError("Timed out: " + description)


def main():
    try:
        stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "180")
        port = stack.compose("port", "proxy", "8080").rsplit(":", 1)[1]
        manager = stack.Client(f"http://127.0.0.1:{port}", "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])

        def broker_client():
            broker_port = stack.compose("port", "rabbit", "15672").rsplit(":", 1)[1]
            client = stack.Client(f"http://127.0.0.1:{broker_port}", "investigations", stack.ENVIRONMENT["RABBIT_PASSWORD"])
            client.auto_csrf = False
            return client

        broker = broker_client()
        queue_url = "/api/queues/%2F/investigation.resolved.v1"
        wait_for(lambda: broker.request("GET", queue_url), "queue declaration")

        def resolve(number):
            ticket = manager.request("POST", "/investigations", {
                "sourceSystem": "messaging-smoke", "sourceRunId": stack.PROJECT,
                "reconciliationId": str(number), "storeId": "ST-0001", "sku": "SKU-00001",
                "expectedQuantity": 92, "countedQuantity": 89,
                "observedAt": "2026-01-21T10:00:00Z", "description": "Synthetic notification test",
                "priority": "HIGH",
            }, expected=201)
            path = "/investigations/" + ticket["id"]
            manager.request("POST", path + "/assignment", {"assignee": "associate-1"})
            manager.request("POST", path + "/start", {})
            manager.request("POST", path + "/resolution", {"resolution": "Confirmed by recount"})
            return ticket["id"]

        def events():
            return manager.request("GET", "/operations/outbox")

        def receipts():
            return manager.request("GET", "/operations/notifications")

        # Stop the broker, then resolve: the business transaction must still succeed.
        stack.compose("stop", "rabbit")
        first_id = resolve(1)
        assert events()[0]["published_at"] is None
        assert receipts() == []
        manager.request("GET", "/actuator/health/readiness")
        stack.compose("start", "rabbit")
        broker = broker_client()
        wait_for(lambda: len(receipts()) == 1, "outbox recovery after broker restart")
        assert receipts()[0]["investigation_id"] == first_id
        wait_for(lambda: events()[0]["published_at"] is not None, "publisher confirmation recorded")
        print("PASS: broker outage does not lose resolution; pending event delivered after recovery", flush=True)

        # Duplicate messages have one database side effect, not exactly-once delivery.
        event_id = receipts()[0]["event_id"]
        def publish(payload):
            result = broker.request("POST", "/api/exchanges/%2F/amq.default/publish", {
                "properties": {"delivery_mode": 2}, "routing_key": "investigation.resolved.v1",
                "payload": payload, "payload_encoding": "string",
            })
            assert result["routed"]

        publish(event_id)
        wait_for(lambda: "inserted=0" in stack.compose("logs", "--no-log-prefix", "worker"), "duplicate consumed")
        assert len(receipts()) == 1
        print("PASS: duplicate delivery records no duplicate notification", flush=True)

        stack.compose("stop", "worker")
        second_id = resolve(2)
        wait_for(lambda: any(event["investigation_id"] == second_id and event["published_at"] is not None
                            for event in events()), "queued while worker stopped")
        assert len(receipts()) == 1
        stack.compose("start", "worker")
        wait_for(lambda: len(receipts()) == 2, "worker restart drains queued event")
        print("PASS: durable queued event survives worker downtime", flush=True)

        publish("malformed-event")
        dead_url = "/api/queues/%2F/investigation.resolved.dead.v1"
        wait_for(lambda: broker.request("GET", dead_url).get("messages", 0) >= 1, "poison message dead-lettered")
        assert len(receipts()) == 2
        print("PASS: poison message reaches dead-letter queue without creating a receipt", flush=True)

        output = stack.ROOT / "evidence/messaging.json"
        output.write_text(json.dumps({"broker_outage_resolution_succeeded": True, "outbox_recovered": True,
                                      "duplicate_delivery_single_receipt": True,
                                      "worker_restart_drained_queue": True, "poison_message_dead_lettered": True,
                                      "external_messages_sent": 0}, indent=2) + "\n")
    finally:
        stack.compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
