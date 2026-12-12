"""Start/stop a persistent local browser workspace with generated demo accounts.

Usage: python scripts/local_workspace.py [start|stop]
Requires Docker Desktop. Credentials are stored outside Git in the local user
application-data directory. Stop preserves the workspace database for next time.
"""

import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
IDENTIFIER = hashlib.sha256(str(ROOT).encode()).hexdigest()[:10]
DATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local/share"))) / "RetailInvestigationDemo" / IDENTIFIER
CONFIG = DATA / "workspace.json"


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "start"
    if action not in ("start", "stop"):
        raise SystemExit("Use start or stop.")
    if not CONFIG.exists():
        if action == "stop":
            print("No browser workspace has been configured.")
            return
        DATA.mkdir(parents=True, exist_ok=True)
        credentials = {key: secrets.token_urlsafe(24) for key in
                       ["DB_PASSWORD", "MANAGER_PASSWORD", "ASSOCIATE_ONE_PASSWORD",
                        "ASSOCIATE_TWO_PASSWORD", "RABBIT_PASSWORD"]}
        CONFIG.write_text(json.dumps(credentials, indent=2) + "\n")
        if os.name != "nt":
            CONFIG.chmod(0o600)
    credentials = json.loads(CONFIG.read_text())
    environment = os.environ.copy()
    environment.update(credentials)
    environment.update({"PROXY_HOST_PORT": "0", "DB_HOST_PORT": "0", "RABBIT_MANAGEMENT_PORT": "0"})
    command = ["docker", "compose", "--project-name", "retail-browser-" + IDENTIFIER,
               "-f", "compose.yaml", "-f", "compose.scale.yaml", "-f", "compose.messaging.yaml"]

    def compose(*args):
        result = subprocess.run([*command, *args], cwd=ROOT, env=environment, text=True,
                                capture_output=True, timeout=900)
        if result.returncode:
            raise RuntimeError("Docker operation failed: " + result.stderr[-2000:])
        return result.stdout.strip()

    if action == "stop":
        compose("stop")
        print("Browser workspace stopped. Its database is preserved.")
        return
    print("Building and starting your local browser workspace…", flush=True)
    compose("up", "-d", "--build")
    compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "300",
            "api", "api2", "proxy", "postgres", "rabbit")
    port = compose("port", "proxy", "8080").rsplit(":", 1)[1]
    # Deliberately do not print generated passwords into terminal/agent logs.
    login_file = DATA / "login.txt"
    login_file.write_text("Local demo accounts (not production credentials)\n\n" +
                         "\n".join(f"{user}\nPassword: {credentials[key]}\n" for user, key in
                                   [("manager-1", "MANAGER_PASSWORD"), ("associate-1", "ASSOCIATE_ONE_PASSWORD"),
                                    ("associate-2", "ASSOCIATE_TWO_PASSWORD")]))
    if os.name != "nt":
        login_file.chmod(0o600)
    print("Workspace: http://127.0.0.1:" + port)
    print("Local account details: " + str(login_file))
    print("Stop with: python scripts/local_workspace.py stop")


if __name__ == "__main__":
    main()
