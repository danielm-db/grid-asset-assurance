"""Tiny wrapper around the Databricks CLI (no Python SDK dependency)."""
import json, subprocess, time

PROFILE = "ct-demo"
WH = "6559fbb705a9d2a9"


def cli(*args, body=None):
    cmd = ["databricks", "-p", PROFILE, *args, "-o", "json"]
    if body is not None:
        cmd[-2:-2] = ["--json", json.dumps(body)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{' '.join(args)} → {r.stderr.strip()[:400]}")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def api(method, path, body=None):
    cmd = ["databricks", "-p", PROFILE, "api", method, path]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{method} {path} → {r.stderr.strip()[:400]}")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def sql(statement, catalog="serverless_stable_bm48c2_catalog", schema="grid_assurance"):
    d = api("post", "/api/2.0/sql/statements", {"warehouse_id": WH, "statement": statement, "wait_timeout": "50s",
                                                "catalog": catalog, "schema": schema})
    while d["status"]["state"] in ("PENDING", "RUNNING"):
        time.sleep(3)
        d = api("get", f"/api/2.0/sql/statements/{d['statement_id']}")
    if d["status"]["state"] != "SUCCEEDED":
        raise RuntimeError(d["status"].get("error", {}).get("message", d["status"]["state"]))
    cols = [c["name"] for c in d["manifest"]["schema"]["columns"]]
    return cols, (d.get("result") or {}).get("data_array") or []
