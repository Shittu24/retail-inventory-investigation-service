"""Run on the disposable EC2 host through Systems Manager, never publicly."""

import json
import os
import secrets
import subprocess
import sys
import time

import container_smoke as stack


def cloud_compose(*arguments):
    # Standard CPU credits intentionally cap cost; cold startup may be slower.
    files = []
    for filename in stack.COMPOSE_FILES:
        files.extend(["--file", str(stack.ROOT / filename)])
    result = subprocess.run(["docker", "compose", "--project-name", stack.PROJECT,
                             *files, *arguments], cwd=stack.ROOT, env=stack.ENVIRONMENT,
                            capture_output=True, text=True, timeout=900)
    if result.returncode:
        raise RuntimeError("Cloud Compose failed: " + result.stderr[-2000:])


def main():
    local = sys.argv[1:] == ["--local"]
    if local:
        parameter = "/local-acceptance/runtime"
        image = "retail-investigation-service:local"
        credentials = {key: secrets.token_urlsafe(32) for key in
                       ["DB_PASSWORD", "MANAGER_PASSWORD", "ASSOCIATE_ONE_PASSWORD",
                        "ASSOCIATE_TWO_PASSWORD", "RABBIT_PASSWORD"]}
    else:
        region, parameter, image = sys.argv[1:]
        result = subprocess.run(
            ["aws", "ssm", "get-parameter", "--region", region, "--name", parameter,
             "--with-decryption", "--output", "json"], capture_output=True, text=True, check=True)
        credentials = json.loads(json.loads(result.stdout)["Parameter"]["Value"])
    stack.ENVIRONMENT.update(credentials)
    stack.ENVIRONMENT.update({"APP_IMAGE": image, "PROXY_HOST_PORT": "0" if local else "8080",
                              "RABBIT_MANAGEMENT_PORT": "0"})
    if not local:
        stack.PROJECT = "retail-cloud-demo"
    stack.COMPOSE_FILES.extend(["compose.scale.yaml", "compose.messaging.yaml", "compose.cloud.yaml"])

    if not local:
        password = subprocess.run(["aws", "ecr", "get-login-password", "--region", region],
                                  capture_output=True, text=True, check=True).stdout
        subprocess.run(["docker", "login", "--username", "AWS", "--password-stdin", image.split("/")[0]],
                       input=password, text=True, capture_output=True, check=True)
        cloud_compose("pull")
    cloud_compose("up", "-d", "--no-build")
    # The non-web worker has no HTTP health check. Verify it by the receipt
    # below, rather than asking Compose to wait for a nonexistent health check.
    cloud_compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "600",
                  "api", "api2", "proxy", "postgres", "rabbit")
    port = stack.compose("port", "proxy", "8080").rsplit(":", 1)[1]
    public = stack.Client("http://127.0.0.1:" + port)
    manager = stack.Client(public.base_url, "manager-1", credentials["MANAGER_PASSWORD"])
    public.request("GET", "/investigations", expected=401)
    instances = set()
    for _ in range(8):
        public.request("GET", "/actuator/health/readiness")
        instances.add(public.last_headers.get("X-Instance-ID"))
    assert instances == {"api-1", "api-2"}, instances
    ticket = manager.request("POST", "/investigations", {
        "sourceSystem": "aws-demo", "sourceRunId": parameter.strip("/").split("/")[0], "reconciliationId": "count-1",
        "storeId": "ST-0001", "sku": "SKU-00001", "expectedQuantity": 92,
        "countedQuantity": 89, "observedAt": "2026-01-21T10:00:00Z",
        "description": "Synthetic AWS acceptance count", "priority": "HIGH"}, expected=201)
    path = "/investigations/" + ticket["id"]
    manager.request("POST", path + "/assignment", {"assignee": "associate-1"})
    other = stack.Client(public.base_url, "associate-2", credentials["ASSOCIATE_TWO_PASSWORD"])
    other.request("GET", path, expected=403)
    manager.request("POST", path + "/start", {})
    resolved = manager.request("POST", path + "/resolution", {"resolution": "Recount confirmed"})
    assert resolved["status"] == "RESOLVED" and resolved["varianceQuantity"] == -3
    for _ in range(90):
        receipts = manager.request("GET", "/operations/notifications")
        if any(row["investigation_id"] == ticket["id"] for row in receipts):
            break
        time.sleep(1)
    else:
        raise AssertionError("Notification receipt did not arrive")
    manager.request("GET", "/actuator/prometheus")
    assert "http_server_requests_seconds" in manager.last_payload
    print("ACCEPTANCE_JSON=" + json.dumps({"authentication": True, "ownership": True,
          "two_api_instances": True, "workflow_and_preserved_variance": True,
          "notification_receipt": True, "prometheus_metrics": True,
          "external_messages_sent": 0}), flush=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        if sys.argv[1:] == ["--local"]:
            cloud_compose("down", "--volumes", "--remove-orphans")
