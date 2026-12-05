#!/usr/bin/env python3
"""Optional local API for the subscriber-care-agent demo.

The GitHub Pages dashboard runs entirely from the frozen snapshot in
docs/snapshot.json. This FastAPI server is only for local use: it
serves the same results and can re-run the simulation on demand.

    pip install fastapi uvicorn
    uvicorn api:app --port 8000
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

try:
    from fastapi import FastAPI
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "FastAPI is not installed. The demo does not need it — it "
        "runs from docs/snapshot.json. For the local API: "
        "pip install fastapi uvicorn") from exc

from care_agent import simulation  # noqa: E402

app = FastAPI(title="subscriber-care-agent")


@app.get("/api/results")
def results():
    return json.loads((ROOT / "sim" / "results.json").read_text())


@app.get("/api/scenarios")
def scenarios():
    return simulation.load_scenarios(ROOT / "sim" / "scenarios.json")


@app.get("/api/memory-scenarios")
def memory_scenarios():
    return simulation.load_scenarios(
        ROOT / "sim" / "memory_scenarios.json")


@app.get("/api/memory-results")
def memory_results():
    return json.loads(
        (ROOT / "sim" / "results.json").read_text())["memory_suite"]


@app.get("/api/partner-results")
def partner_results():
    return json.loads(
        (ROOT / "sim" / "partner_results.json").read_text())


@app.get("/api/telemetry")
def telemetry():
    return json.loads((ROOT / "sim" / "results.json")
                      .read_text())["telemetry_comparison"]


@app.post("/api/run")
def run():
    import subprocess
    subprocess.run(
        [sys.executable, str(ROOT / "sim" / "run_simulation.py")],
        check=True, capture_output=True, text=True)
    return json.loads((ROOT / "sim" / "results.json").read_text())
