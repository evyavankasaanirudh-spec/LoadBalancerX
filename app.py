"""Local application reliability demonstration. Python 3.10+, standard library."""
import os
import collections
import json
import math
import random
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOCK = threading.RLock()
SERVERS = [{"id": i, "mode": "normal", "capacity": c, "active": 0,
            "latency": 0.04, "healthy": True, "sent": 0,
            "failures": 0, "open_until": 0.0, "last_probe": 0.0}
           for i, c in enumerate((3, 2, 1))]
EVENTS = collections.deque(maxlen=150)
SAMPLES = collections.deque(maxlen=2000)
HISTORY = collections.deque(maxlen=180)
STATE = {"algorithm": "adaptive", "cursor": 0, "load": False, "total": 0,
         "failed": 0, "load_rate": 8}
PORT = int(os.environ.get("PORT", "8765"))


def event(kind, message):
    with LOCK:
        EVENTS.appendleft({"time": time.time(), "kind": kind, "message": message})


def reply(handler, status, data, content_type="application/json"):
    body = json.dumps(data).encode() if content_type == "application/json" else data
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    try:
        handler.wfile.write(body)
    except (BrokenPipeError, ConnectionResetError):
        pass


class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Backend(QuietHandler):
    def do_GET(self):
        s = SERVERS[self.server.index]
        with LOCK:
            mode = s["mode"]
            if self.path == "/health":
                reply(self, 503 if mode == "down" else 200, {"mode": mode})
                return
        if mode == "down":
            reply(self, 503, {"error": "unavailable"})
            return
        time.sleep(0.65 if mode == "slow" else 0.035 / s["capacity"])
        reply(self, 200, {"server": s["id"] + 1, "result": "processed"})


def probe():
    while True:
        for s in SERVERS:
            start = time.monotonic()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT+1+s['id']}/health", timeout=0.4):
                    healthy = True
            except OSError:
                healthy = False
            with LOCK:
                if healthy != s["healthy"]:
                    event("health", f"Server {s['id']+1} {'recovered' if healthy else 'unavailable'}")
                s["healthy"] = healthy
                s["last_probe"] = time.time()
        time.sleep(0.5)


def select_server(excluded=()):
    with LOCK:
        now = time.time()
        pool = [s for s in SERVERS if s["id"] not in excluded and s["healthy"] and s["open_until"] <= now]
        if not pool:
            return None
        algorithm = STATE["algorithm"]
        cursor = STATE["cursor"]
        STATE["cursor"] += 1
        if algorithm == "round_robin":
            s = pool[cursor % len(pool)]
        elif algorithm == "weighted":
            slots = [s for s in pool for _ in range(s["capacity"])]
            s = slots[cursor % len(slots)]
        elif algorithm == "least_connections":
            s = min(pool, key=lambda x: (x["active"], (x["id"] - cursor) % 3))
        else:
            s = min(pool, key=lambda x: ((x["active"] + 1) * max(x["latency"], .01) / x["capacity"],
                                         (x["id"] - cursor) % 3))
        s["active"] += 1
        return s


def route():
    start = time.monotonic()
    result = None
    attempted = set()
    for _ in range(2):
        s = select_server(attempted)
        if s is None:
            break
        if s["id"] in attempted:
            with LOCK:
                s["active"] -= 1
            break
        attempted.add(s["id"])
        t = time.monotonic()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT+1+s['id']}/work", timeout=0.35) as response:
                result = json.load(response)
        except (OSError, ValueError):
            with LOCK:
                s["failures"] += 1
                if s["failures"] >= 2:
                    s["open_until"] = time.time() + 3
                    event("circuit", f"Server {s['id']+1} paused for 3 seconds after repeated failures")
        else:
            with LOCK:
                s["failures"] = 0
                s["sent"] += 1
            break
        finally:
            elapsed = time.monotonic() - t
            with LOCK:
                s["active"] -= 1
                s["latency"] = .75 * s["latency"] + .25 * elapsed
    duration = time.monotonic() - start
    with LOCK:
        STATE["total"] += 1
        if result is None:
            STATE["failed"] += 1
        SAMPLES.append((time.time(), duration, result is not None))
    return result


def load_worker():
    while True:
        with LOCK:
            enabled, rate = STATE["load"], STATE["load_rate"]
        if enabled:
            threading.Thread(target=route, daemon=True).start()
        time.sleep(1 / rate if enabled else .2)


def sample_worker():
    while True:
        with LOCK:
            now = time.time()
            recent = [x for x in SAMPLES if x[0] >= now - 5]
            durations = sorted(x[1] * 1000 for x in recent)
            p95 = durations[max(0, math.ceil(len(durations) * .95) - 1)] if durations else 0
            HISTORY.append({"time": now, "rps": len(recent) / 5, "p95": round(p95, 1)})
        time.sleep(1)


def snapshot():
    with LOCK:
        now = time.time()
        servers = [dict(s, circuit_open=s["open_until"] > now) for s in SERVERS]
        diagnoses = []
        for s in SERVERS:
            if not s["healthy"]:
                diagnoses.append(f"Server {s['id']+1}: health check failed; service unavailable.")
            elif s["open_until"] > now:
                diagnoses.append(f"Server {s['id']+1}: repeated request failures; temporarily paused.")
            elif s["latency"] > .2:
                diagnoses.append(f"Server {s['id']+1}: elevated request time; simulated slowdown is a possible cause.")
        return {"servers": servers, "events": list(EVENTS)[:30], "history": list(HISTORY),
                "state": dict(STATE), "diagnoses": diagnoses}


class Dashboard(QuietHandler):
    def do_GET(self):
        if self.path == "/api/state":
            reply(self, 200, snapshot())
        elif self.path == "/":
            reply(self, 200, Path(__file__).with_name("index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/request":
            result = route()
            reply(self, 200 if result else 503, result or {"error": "no available server"})
        else:
            reply(self, 404, {})

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size > 4096:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            with LOCK:
                if self.path == "/api/control":
                    if "algorithm" in data:
                        if data["algorithm"] not in ("round_robin", "weighted", "least_connections", "adaptive"):
                            raise ValueError()
                        STATE["algorithm"] = data["algorithm"]
                        event("routing", "Routing algorithm changed")
                    if "load" in data:
                        STATE["load"] = bool(data["load"])
                    if "rate" in data:
                        STATE["load_rate"] = max(1, min(30, int(data["rate"])))
                elif self.path == "/api/server":
                    i = int(data["id"])
                    if i not in range(3) or data["mode"] not in ("normal", "slow", "down"):
                        raise ValueError()
                    s = SERVERS[i]
                    s["mode"] = data["mode"]
                    if s["mode"] == "normal":
                        s["open_until"] = 0
                        s["failures"] = 0
                    event("scenario", f"Server {i+1} set to {s['mode']}")
                else:
                    reply(self, 404, {})
                    return
            reply(self, 200, {"ok": True})
        except (ValueError, KeyError, TypeError):
            reply(self, 400, {"error": "invalid input"})


def main():
    instances = []
    try:
        for s in SERVERS:
            server = ThreadingHTTPServer(("127.0.0.1", PORT + 1 + s["id"]), Backend)
            server.index = s["id"]
            instances.append(server)
        dashboard = ThreadingHTTPServer(("0.0.0.0", PORT), Dashboard)
    except OSError as exc:
        for server in instances:
            server.server_close()
        raise SystemExit(f"Could not start local servers on ports {PORT}–{PORT+3}: {exc}")
    for server in instances:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    for worker in (probe, load_worker, sample_worker):
        threading.Thread(target=worker, daemon=True).start()
    print(f"LoadBalancerX dashboard: http://127.0.0.1:{PORT}", flush=True)
    try:
        dashboard.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        dashboard.server_close()
        for server in instances:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
