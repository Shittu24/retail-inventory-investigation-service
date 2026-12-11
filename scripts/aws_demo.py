"""Create, verify and destroy an isolated AWS demonstration.

Requires a working default AWS profile and the locally tested Docker image.
Passwords travel through SecureString, not Terraform state or command output.
The finally block attempts cleanup after both success and partial failures.
"""

import base64
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import tarfile
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infra/aws"
REGION = "us-east-1"
PROJECT = "retail-demo-" + uuid.uuid4().hex[:10]
ENV = os.environ.copy()
ENV.update({"AWS_PROFILE": "default", "AWS_DEFAULT_REGION": REGION, "AWS_PAGER": "",
            "AWS_CLI_OUTPUT_ENCODING": "utf-8", "AWS_MAX_ATTEMPTS": "2"})


def run(args, *, data=None, timeout=1200, environment=None):
    if args[0] == "aws":
        args = [*args, "--cli-connect-timeout", "10", "--cli-read-timeout", "15"]
        timeout = 90
    result = subprocess.run(args, cwd=ROOT, env=environment or ENV, input=data, text=True, encoding="utf-8",
                            capture_output=True, timeout=timeout)
    if result.returncode:
        # Do not echo arguments: a caller may have supplied a generated password.
        raise RuntimeError(f"{args[0]} failed: {result.stderr[-1500:]}")
    return result.stdout


def aws(*args):
    # Retrying an observation is safe. Do not automatically replay mutations.
    read_only = len(args) > 1 and args[1].startswith(("get-", "describe-", "list-"))
    for attempt in range(3):
        try:
            return json.loads(run(["aws", *args, "--region", REGION, "--output", "json"]))
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            transient = isinstance(error, subprocess.TimeoutExpired) or any(
                marker in str(error).lower() for marker in
                ["read timeout", "connect timeout", "endpoint url", "throttl", "invocationdoesnotexist"])
            if not read_only or not transient or attempt == 2:
                raise
            print("Retrying a transient AWS status request", flush=True)
            time.sleep(3 * (attempt + 1))


def terraform(*args):
    # Refresh for each Terraform operation, especially destroy. Do not freeze
    # one temporary session for the entire deployment and cleanup lifecycle.
    credentials = json.loads(run(["aws", "configure", "export-credentials", "--format", "process"]))
    environment = ENV.copy()
    environment.pop("AWS_PROFILE", None)
    environment.update({"AWS_ACCESS_KEY_ID": credentials["AccessKeyId"],
                        "AWS_SECRET_ACCESS_KEY": credentials["SecretAccessKey"]})
    if credentials.get("SessionToken"):
        environment["AWS_SESSION_TOKEN"] = credentials["SessionToken"]
    result = run(["terraform", f"-chdir={INFRA}", *args], environment=environment)
    with (ROOT / "target/aws-terraform.log").open("a", encoding="utf-8") as log:
        log.write(result)
    return result


def main():
    (ROOT / "target").mkdir(exist_ok=True)
    aws("sts", "get-caller-identity")
    terraform("init", "-input=false")
    if (INFRA / "terraform.tfstate").exists() and terraform("state", "list").strip():
        raise RuntimeError("Existing Terraform resources found; inspect them before starting another demo")
    run(["docker", "image", "inspect", "retail-investigation-service:local"])
    parameter = f"/{PROJECT}/runtime"
    evidence = {"project": PROJECT, "region": REGION,
                "started_at": datetime.now(timezone.utc).isoformat(), "acceptance": None,
                "terraform_destroyed": False, "parameter_deleted": False}
    parameter_created = False
    try:
        print("Planning isolated infrastructure: " + PROJECT, flush=True)
        terraform("plan", "-input=false", f"-var=project_name={PROJECT}", "-out=demo.tfplan")
        plan = json.loads(terraform("show", "-json", "demo.tfplan"))
        changes = plan.get("resource_changes", [])
        assert all(c["change"]["actions"] in (["create"], ["read"], ["no-op"]) for c in changes)
        print("Applying create-only plan", flush=True)
        terraform("apply", "-input=false", "demo.tfplan")
        outputs = json.loads(terraform("output", "-json"))
        instance = outputs["instance_id"]["value"]
        repository = outputs["repository_url"]["value"]
        evidence["instance_id"] = instance
        password = run(["aws", "ecr", "get-login-password", "--region", REGION])
        run(["docker", "login", "--username", "AWS", "--password-stdin", repository.split("/")[0]], data=password)
        image = repository + ":demo"
        run(["docker", "tag", "retail-investigation-service:local", image])
        print("Uploading tested application image", flush=True)
        run(["docker", "push", image])
        digest = aws("ecr", "describe-images", "--repository-name", PROJECT,
                     "--image-ids", "imageTag=demo")["imageDetails"][0]["imageDigest"]
        image = repository + "@" + digest
        evidence["image_digest"] = digest
        passwords = {key: secrets.token_urlsafe(32) for key in
                     ["DB_PASSWORD", "MANAGER_PASSWORD", "ASSOCIATE_ONE_PASSWORD",
                      "ASSOCIATE_TWO_PASSWORD", "RABBIT_PASSWORD"]}
        # Local OS temp directory, outside the repository and Terraform state.
        with tempfile.TemporaryDirectory() as temporary:
            payload = Path(temporary) / "parameter.json"
            payload.write_text(json.dumps({"Name": parameter, "Type": "SecureString",
                                          "Value": json.dumps(passwords)}), encoding="utf-8")
            aws("ssm", "put-parameter", "--cli-input-json", "file://" + str(payload))
            parameter_created = True
        bundle = io.BytesIO()
        with tarfile.open(fileobj=bundle, mode="w:gz") as archive:
            for filename in ["compose.yaml", "compose.scale.yaml", "compose.messaging.yaml",
                             "compose.cloud.yaml", "deploy/nginx.conf", "scripts/container_smoke.py",
                             "scripts/aws_remote_check.py"]:
                archive.add(ROOT / filename, arcname=filename)
        encoded = base64.b64encode(bundle.getvalue()).decode()
        print("Waiting for Systems Manager registration", flush=True)
        for _ in range(90):
            hosts = aws("ssm", "describe-instance-information", "--filters",
                        json.dumps([{"Key": "InstanceIds", "Values": [instance]}]))["InstanceInformationList"]
            if hosts and hosts[0]["PingStatus"] == "Online":
                break
            time.sleep(5)
        else:
            raise RuntimeError("SSM registration timed out")
        commands = ["set -eu", "for n in $(seq 1 120); do test -f /opt/retail-demo/bootstrap-complete && break; sleep 5; done",
                    "test -f /opt/retail-demo/bootstrap-complete", "cd /opt/retail-demo",
                    f"echo '{encoded}' | base64 -d | tar xz",
                    f"python3 scripts/aws_remote_check.py {REGION} {parameter} {image}"]
        command = aws("ssm", "send-command", "--instance-ids", instance,
                      "--document-name", "AWS-RunShellScript", "--parameters",
                      json.dumps({"commands": commands, "executionTimeout": ["1200"]}))["Command"]["CommandId"]
        print("Running cloud acceptance checks", flush=True)
        for _ in range(270):
            time.sleep(5)
            result = aws("ssm", "get-command-invocation", "--command-id", command, "--instance-id", instance)
            if result["Status"] in ["Pending", "InProgress", "Delayed"]:
                continue
            if result["Status"] != "Success":
                raise RuntimeError("Remote check failed: " + result.get("StandardErrorContent", "")[-2000:])
            marker = result["StandardOutputContent"].split("ACCEPTANCE_JSON=", 1)[1].splitlines()[0]
            evidence["acceptance"] = json.loads(marker)
            print("Cloud acceptance checks passed", flush=True)
            break
        else:
            raise RuntimeError("Cloud acceptance timed out")
    finally:
        print("Removing demo credentials and Terraform resources", flush=True)
        try:
            if parameter_created:
                run(["aws", "ssm", "delete-parameter", "--name", parameter, "--region", REGION])
            evidence["parameter_deleted"] = True
        finally:
            try:
                terraform("destroy", "-auto-approve", "-input=false", f"-var=project_name={PROJECT}")
                evidence["terraform_destroyed"] = not terraform("state", "list").strip()
            finally:
                evidence["finished_at"] = datetime.now(timezone.utc).isoformat()
                (ROOT / "evidence/aws-demo.json").write_text(json.dumps(evidence, indent=2) + "\n")
        print("Cleanup verified: " + str(evidence["terraform_destroyed"]), flush=True)


if __name__ == "__main__":
    main()
