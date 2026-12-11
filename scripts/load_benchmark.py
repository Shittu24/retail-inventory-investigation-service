"""Small closed-loop HTTP benchmark, not a claim about production user capacity."""

from concurrent.futures import ThreadPoolExecutor
import json
import math
import statistics
import time
import uuid

import container_smoke as stack


def main():
    try:
        stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "180")
        port = stack.compose("port", "api", "8080").rsplit(":", 1)[1]
        base_url = f"http://127.0.0.1:{port}"
        password = stack.ENVIRONMENT["MANAGER_PASSWORD"]

        def operation(number):
            client = stack.Client(base_url, "manager-1", password)
            started = time.perf_counter()
            succeeded = True
            try:
                if number % 5 == 0:
                    client.request("POST", "/investigations", {
                        "sourceSystem": "load-benchmark", "sourceRunId": stack.PROJECT,
                        "reconciliationId": str(uuid.uuid4()), "storeId": "ST-0001", "sku": "SKU-00001",
                        "expectedQuantity": 92, "countedQuantity": 89,
                        "observedAt": "2026-01-21T10:00:00Z",
                        "description": "Synthetic load benchmark", "priority": "HIGH",
                    }, expected=201)
                else:
                    client.request("GET", "/investigations?storeId=ST-0001&size=20")
            except Exception:
                succeeded = False
            return (time.perf_counter() - started) * 1000, succeeded

        for number in range(1, 5):
            operation(number)

        phases = []
        for concurrency in (1, 4, 8):
            started = time.perf_counter()
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                results = list(executor.map(operation, range(60)))
            elapsed = time.perf_counter() - started
            times = sorted(result[0] for result in results)
            successes = sum(result[1] for result in results)
            phase = {
                "concurrency": concurrency, "operations": 60, "successes": successes,
                "errors": 60 - successes, "elapsed_seconds": elapsed,
                "operations_per_second": 60 / elapsed,
                "median_ms": statistics.median(times), "p95_ms": times[math.ceil(.95 * len(times)) - 1],
            }
            phases.append(phase)
            print(json.dumps(phase), flush=True)

        evidence = {
            "workload": "48 authenticated searches and 12 creates per phase; each create includes CSRF fetch.",
            "model": "Closed-loop, fixed 60 operations per phase, 1/4/8 concurrent clients in that order.",
            "limits": "Local Docker, 512 MB API limit; small sample, sequential phases, no production capacity claim. BCrypt runs on every request.",
            "phases": phases,
        }
        output = stack.ROOT / "evidence/http-load.json"
        output.parent.mkdir(exist_ok=True)
        output.write_text(json.dumps(evidence, indent=2) + "\n")
        assert all(phase["errors"] == 0 for phase in phases), "Load run had failed operations; inspect evidence"
    finally:
        stack.compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
