# LoadBalancerX

A local Python demonstration of application traffic distribution, performance diagnosis and recovery. Three HTTP backend instances run on the loopback interface. A browser dashboard displays a rotatable 3D topology and live metrics.

## Requirements and apps

- Python 3.10 or newer. No third-party Python packages are required.
- A modern browser such as Edge or Chrome.
- Cisco Packet Tracer is optional for a separate classroom topology illustration. This project does not connect to Packet Tracer or send its traffic through it. The interactive 3D simulation is built into the browser dashboard.

## Run on Windows

Extract the ZIP, open PowerShell in the LoadBalancerX folder, and run:

```powershell
py app.py
```

If the Python launcher is unavailable, use `python app.py`. Open the address printed in the terminal, normally http://127.0.0.1:8765. Press Ctrl+C in the terminal to stop.

Ports 8765–8768 must be available. All listeners bind to 127.0.0.1. This is a classroom prototype and is not intended for public deployment.

## Demonstration

1. Select Round robin and start traffic. Observe requests moving through the 3D view and the server counters increasing. Drag the view to rotate it.
2. Select Slow on Server 2. Watch its response time rise and the probable-cause panel update.
3. Select Stop on Server 2. After the next health check, new requests go to the remaining healthy servers. The timeline records the scenario and health change.
4. Select Restore. After a successful health check, the server can receive requests again.
5. Compare Weighted round robin, Least connections and Adaptive under the same traffic rate. Adaptive uses observed latency, active requests and configured capacity.
6. Stop traffic and use Send request for a single request.

## Review 2 coverage

| Module | Implemented scope |
| --- | --- |
| A · Intelligent Traffic Management | Round robin, weighted round robin, least connections and a lightweight adaptive score. |
| B · Network Threat Detection | Excluded. No packet inspection, threat detection or IP blocking. |
| C · Root Cause Analysis | Rule-based probable causes from health and response-time observations. No CPU or memory measurements. |
| D · Fault Tolerance | Health checks, timeout, one retry on a different server, temporary circuit pause and automatic re-entry. Recovery is immediate after health checks pass and the pause expires. |
| E · Dashboard | Interactive 3D topology, server cards, traffic and P95 charts, probable causes and a recent event timeline. |

Four of five modules have prototype functionality. Metrics and events are kept in memory and reset on restart. The dashboard displays recent events and trends, with no persistent incident reports. The Slow and Stop controls simulate backend behavior; they do not stop operating-system processes. Traffic dots summarize successful requests and are illustrative.

## Verification

```powershell
py -m unittest -v test_app
py smoke_test.py
```

The smoke test starts a local instance, verifies distribution, simulates an unavailable backend and checks recovery. Stop any running demo before executing it.
