"""Verify distribution, shared CSRF sessions and one-instance failure."""

import json
import time
import container_smoke as stack

stack.COMPOSE_FILES.append("compose.scale.yaml")
stack.ENVIRONMENT["PROXY_HOST_PORT"] = "0"


def url(service):
    port = stack.compose("port", service, "8080").rsplit(":", 1)[1]
    return f"http://127.0.0.1:{port}"


def main():
    try:
        stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "180")
        manager = stack.Client(url("proxy"), "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
        seen = set()
        for _ in range(12):
            manager.request("GET", "/investigations")
            seen.add(manager.last_headers["X-Instance-ID"])
        assert seen == {"api-1", "api-2"}, seen

        # Force token creation on API 1 and submission on API 2 using the same cookie.
        cross_node = stack.Client(url("api"), "manager-1", stack.ENVIRONMENT["MANAGER_PASSWORD"])
        cross_node.csrf()
        cross_node.base_url = url("api2")
        cross_node.auto_csrf = False
        ticket = cross_node.request("POST", "/investigations", {
            "sourceSystem": "scale-smoke", "sourceRunId": stack.PROJECT,
            "reconciliationId": "cross-node", "storeId": "ST-0001", "sku": "SKU-00001",
            "expectedQuantity": 92, "countedQuantity": 89, "observedAt": "2026-01-21T10:00:00Z",
            "description": "Cross-node CSRF demonstration", "priority": "HIGH",
        }, expected=201)
        assert cross_node.last_headers["X-Instance-ID"] == "api-2"

        stack.compose("stop", "api")
        for _ in range(6):
            manager.request("GET", "/investigations/" + ticket["id"])
            assert manager.last_headers["X-Instance-ID"] == "api-2"
        stack.compose("start", "api")
        stack.wait_ready(stack.Client(url("api")))
        time.sleep(6)  # Allow Docker DNS / passive-failure window to expire.
        recovered = set()
        for _ in range(12):
            manager.request("GET", "/investigations")
            recovered.add(manager.last_headers["X-Instance-ID"])
        assert recovered == {"api-1", "api-2"}
        output = stack.ROOT / "evidence/load-balancing.json"
        output.write_text(json.dumps({"both_instances_served_requests": True,
                                      "cross_instance_csrf_write": True,
                                      "reads_survived_one_api_stop": True,
                                      "restarted_api_rejoined": True}, indent=2) + "\n")
        print("PASS: distribution, cross-node CSRF, failover reads and rejoin", flush=True)
    finally:
        stack.compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
