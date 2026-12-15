"""Exercise a disposable Compose stack using only Python's standard library.

Build retail-investigation-service:local first. A unique project name isolates
containers, networks and the database volume from the developer's normal stack.
"""

import base64
import http.client
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid


ROOT = Path(__file__).resolve().parents[1]
PROJECT = "investigation-smoke-" + uuid.uuid4().hex[:12]
COMPOSE_FILES = ["compose.yaml"]
ENVIRONMENT = os.environ.copy()
ENVIRONMENT.update({
    # Acceptance runs must never inherit paid-provider credentials from the host.
    "AI_ENABLED": "false", "OPENAI_API_KEY": "", "OPENAI_MODEL": "",
    "DB_PASSWORD": secrets.token_urlsafe(24),
    "MANAGER_PASSWORD": secrets.token_urlsafe(24),
    "ASSOCIATE_ONE_PASSWORD": secrets.token_urlsafe(24),
    "ASSOCIATE_TWO_PASSWORD": secrets.token_urlsafe(24),
    # Port zero lets Docker choose unused host ports.
    "API_HOST_PORT": "0",
    "DB_HOST_PORT": "0",
    "ZIPKIN_HOST_PORT": "0",
})


def compose(*arguments):
    files = []
    for filename in COMPOSE_FILES:
        files.extend(["--file", str(ROOT / filename)])
    result = subprocess.run(
        ["docker", "compose", "--project-name", PROJECT, *files, *arguments],
        cwd=ROOT, env=ENVIRONMENT, text=True, capture_output=True, timeout=240,
    )
    if result.returncode != 0:
        # Never print the Compose environment or render an interpolated config.
        raise RuntimeError(f"Compose {arguments[0]} failed: {result.stderr[-2000:]}")
    return result.stdout.strip()


class Client:
    def __init__(self, base_url, username=None, password=None):
        self.auto_csrf = True
        self.base_url = base_url
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.headers = {}
        if username is not None:
            encoded = base64.b64encode(f"{username}:{password}".encode()).decode()
            self.headers["Authorization"] = f"Basic {encoded}"

    def request(self, method, path, body=None, expected=200):
        # Basic authentication can clear a previous CSRF token. Refresh before
        # every write rather than assuming one token lasts for the whole workflow.
        if method == "POST" and self.auto_csrf:
            self.csrf()
        headers = self.headers.copy()
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=15)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            payload = response.read()
            self.last_payload = payload.decode()
            self.last_headers = dict(response.headers)
            if response.code != expected:
                raise AssertionError(f"{method} {path}: expected {expected}, got {response.code}")
            if not payload or "application/json" not in response.headers.get("Content-Type", ""):
                return None
            return json.loads(payload)

    def csrf(self):
        token = self.request("GET", "/csrf")
        self.headers[token["headerName"]] = token["token"]


def wait_ready(client):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            client.request("GET", "/actuator/health/readiness")
            return
        except (AssertionError, OSError, http.client.HTTPException):
            # Connection refusal/reset is expected while the JVM is restarting.
            time.sleep(2)
    raise AssertionError("API did not become ready within 90 seconds")


def main():
    try:
        compose("up", "--detach", "--no-build", "--wait", "--wait-timeout", "180")
        port = compose("port", "api", "8080").rsplit(":", 1)[1]
        base_url = f"http://127.0.0.1:{port}"
        public = Client(base_url)
        manager = Client(base_url, "manager-1", ENVIRONMENT["MANAGER_PASSWORD"])
        associate = Client(base_url, "associate-1", ENVIRONMENT["ASSOCIATE_ONE_PASSWORD"])
        other = Client(base_url, "associate-2", ENVIRONMENT["ASSOCIATE_TWO_PASSWORD"])

        public.request("GET", "/actuator/health/readiness")
        public.request("GET", "/investigations", expected=401)
        Client(base_url, "manager-1", "wrong-password").request(
            "GET", "/investigations", expected=401)
        evidence = {
            "sourceSystem": "container-smoke", "sourceRunId": PROJECT,
            "reconciliationId": "count-1", "storeId": "ST-0001", "sku": "SKU-00001",
            "expectedQuantity": 92, "countedQuantity": 89,
            "observedAt": "2026-01-21T10:00:00Z",
            "description": "Disposable container acceptance evidence.", "priority": "HIGH",
        }
        ticket = manager.request("POST", "/investigations", evidence, expected=201)
        path = "/investigations/" + ticket["id"]
        manager.request("POST", path + "/assignment", {"assignee": "associate-1"})
        other.request("GET", path, expected=403)
        associate.request("POST", path + "/comments", {"text": "Recount confirmed."}, expected=204)
        associate.request("POST", path + "/start", {})
        resolved = associate.request("POST", path + "/resolution", {"resolution": "Shortage confirmed."})
        assert resolved["status"] == "RESOLVED"
        assert resolved["varianceQuantity"] == -3
        history = manager.request("GET", path + "/history")
        assert [event["actor"] for event in history] == ["manager-1"] + ["associate-1"] * 3

        # The real container must run without root privileges.
        assert compose("exec", "--no-TTY", "api", "id", "-u") == "10001"
        print("PASS: health, authentication, ownership, workflow, history and non-root runtime", flush=True)

        compose("restart", "api")
        # Docker may allocate a different host port when restarting a port-zero
        # container. Rediscover it instead of polling the previous address.
        port = compose("port", "api", "8080").rsplit(":", 1)[1]
        base_url = f"http://127.0.0.1:{port}"
        public = Client(base_url)
        manager = Client(base_url, "manager-1", ENVIRONMENT["MANAGER_PASSWORD"])
        wait_ready(public)
        assert manager.request("GET", path)["status"] == "RESOLVED"
        print("PASS: investigation persists across API restart", flush=True)

        # Readiness should fail for a database outage; liveness should stay up.
        compose("stop", "postgres")
        public.request("GET", "/actuator/health/readiness", expected=503)
        public.request("GET", "/actuator/health/liveness")
        compose("start", "postgres")
        wait_ready(public)
        assert manager.request("GET", path)["countedQuantity"] == 89
        print("PASS: database outage readiness, liveness and recovery with persistent data", flush=True)

        if "--observability" in sys.argv:
            other = Client(base_url, "associate-2", ENVIRONMENT["ASSOCIATE_TWO_PASSWORD"])
            manager.request("GET", "/actuator/prometheus")
            assert "http_server_requests_seconds" in manager.last_payload
            assert "hikaricp_connections" in manager.last_payload
            other.request("GET", "/actuator/prometheus", expected=403)
            log_output = compose("logs", "--no-log-prefix", "api")
            for key in ("DB_PASSWORD", "MANAGER_PASSWORD", "ASSOCIATE_ONE_PASSWORD", "ASSOCIATE_TWO_PASSWORD"):
                assert ENVIRONMENT[key] not in log_output
            log_records = [json.loads(line) for line in log_output.splitlines() if line.startswith("{")]
            request_logs = [record for record in log_records if record.get("message") == "HTTP request completed"]
            assert request_logs and request_logs[-1].get("requestId")
            zipkin_port = compose("port", "zipkin", "9411").rsplit(":", 1)[1]
            traces = []
            for _ in range(30):
                with urllib.request.urlopen(f"http://127.0.0.1:{zipkin_port}/api/v2/traces?limit=1", timeout=5) as response:
                    traces = json.load(response)
                if traces:
                    break
                time.sleep(1)
            assert traces, "No trace reached Zipkin"
            output = ROOT / "evidence/observability.json"
            output.parent.mkdir(exist_ok=True)
            output.write_text(json.dumps({"structured_request_logs": True, "passwords_absent_from_logs": True,
                                          "prometheus_http_and_pool_metrics": True,
                                          "associate_metrics_access_denied": True,
                                          "zipkin_trace_received": True}, indent=2) + "\n")
            print("PASS: structured logs, protected metrics and trace export to Zipkin", flush=True)
    finally:
        # Only the unique project created above is removed, including its test volume.
        compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    if "--observability" in sys.argv:
        COMPOSE_FILES.append("compose.observability.yaml")
    main()
