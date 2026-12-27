"""Start the local demo and verify routing, outage exclusion, and recovery."""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8765"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=3) as r:
        return json.load(r)


def post(path, data):
    req = urllib.request.Request(BASE + path, json.dumps(data).encode(),
                                 {"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.load(r)


def wait_for(predicate):
    end = time.monotonic() + 8
    while time.monotonic() < end:
        try:
            if predicate():
                return
        except OSError:
            pass
        time.sleep(.15)
    raise AssertionError("Timed out waiting for demo state")


if __name__ == "__main__":
    proc = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("app.py"))],
                            stdout=subprocess.DEVNULL)
    try:
        wait_for(lambda: len(get("/api/state")["servers"]) == 3)
        post("/api/control", {"algorithm": "round_robin"})
        assert {get("/request")["server"] for _ in range(3)} == {1, 2, 3}
        post("/api/server", {"id": 1, "mode": "down"})
        wait_for(lambda: not get("/api/state")["servers"][1]["healthy"])
        assert all(get("/request")["server"] != 2 for _ in range(6))
        post("/api/server", {"id": 1, "mode": "normal"})
        wait_for(lambda: get("/api/state")["servers"][1]["healthy"])
        assert {get("/request")["server"] for _ in range(3)} == {1, 2, 3}
        print("Local routing, outage exclusion, and recovery passed.")
    finally:
        proc.terminate()
        proc.wait(timeout=5)
