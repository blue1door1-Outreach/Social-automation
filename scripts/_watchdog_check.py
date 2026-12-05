"""One-off: dispatch the watchdog in dry-run mode and read its result."""

from __future__ import annotations

import subprocess
import sys
import time

import requests

REPO = "blue1door1-Outreach/Social-automation"
credential = subprocess.run(
    ["git", "credential", "fill"],
    input="protocol=https\nhost=github.com\npath=blue1door1-Outreach/Social-automation.git\n\n",
    text=True,
    capture_output=True,
    check=True,
).stdout
token = ""
for line in credential.splitlines():
    if line.startswith("password="):
        token = line.split("=", 1)[1].strip()

headers = {
    "Authorization": f"Bearer {token}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "khuje-nao-watchdog-check",
}

# Wait for the new workflow to be registered on the default branch.
for attempt in range(10):
    found = requests.get(
        f"https://api.github.com/repos/{REPO}/actions/workflows",
        headers=headers,
        timeout=30,
    ).json()
    names = {item["path"] for item in found.get("workflows", [])}
    if ".github/workflows/watchdog.yml" in names:
        print("registered after", attempt, "checks")
        break
    time.sleep(6)

response = requests.post(
    f"https://api.github.com/repos/{REPO}/actions/workflows/watchdog.yml/dispatches",
    headers=headers,
    json={"ref": "main", "inputs": {"dry_run": "true"}},
    timeout=30,
)
print("dispatch", response.status_code)
if response.status_code >= 300:
    print(response.text[:400])
    raise SystemExit(1)

newest = None
deadline = time.time() + 420
while time.time() < deadline:
    time.sleep(15)
    runs = requests.get(
        f"https://api.github.com/repos/{REPO}/actions/workflows/watchdog.yml/runs?per_page=3",
        headers=headers,
        timeout=30,
    ).json()
    if not runs.get("workflow_runs"):
        continue
    newest = runs["workflow_runs"][0]
    print("run", newest["id"], newest["status"], newest["conclusion"])
    if newest["status"] == "completed":
        break

jobs = requests.get(
    f"https://api.github.com/repos/{REPO}/actions/runs/{newest['id']}/jobs",
    headers=headers,
    timeout=30,
).json()
for job in jobs.get("jobs", []):
    print("job", job["name"], job["conclusion"])

log = requests.get(
    f"https://api.github.com/repos/{REPO}/actions/jobs/{jobs['jobs'][0]['id']}/logs",
    headers=headers,
    timeout=60,
)
for line in log.text.splitlines():
    if "checking" in line or "OK:" in line or "Missing" in line or "dry run" in line or "paused" in line:
        print("LOG:", line.strip()[:160])
