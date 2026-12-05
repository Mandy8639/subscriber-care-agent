"""Memory suite: frozen set, cross-session recall, hash lock."""

import json
import shutil
from pathlib import Path

import pytest

from care_agent import simulation

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "sim" / "memory_scenarios.json"


def test_memory_set_loads_and_hash_matches():
    scenarios = simulation.load_scenarios(MEM)
    assert len(scenarios) == 8
    caps = {s["capability"] for s in scenarios}
    assert any("cross-session" in c for c in caps)
    assert any("stale" in c for c in caps)
    assert any("expired" in c for c in caps)
    assert any("isolation" in c for c in caps)


def test_memory_suite_text_channel_passes_in_both_modes():
    scenarios = simulation.load_scenarios(MEM)
    for mode in ("trimmed", "full"):
        out = simulation.run_memory_simulation(
            scenarios, runs_per_scenario=2, channels=("text",),
            context_mode=mode)
        assert out["headline"]["text"]["pass_rate"] == 1.0, mode


def test_memory_set_hash_lock_refuses_tampering(tmp_path):
    target = tmp_path / "memory_scenarios.json"
    shutil.copy(MEM, target)
    shutil.copy(MEM.with_suffix(".sha256"),
                tmp_path / "memory_scenarios.sha256")
    data = json.loads(target.read_text())
    data["scenarios"][0]["title"] = "tampered"
    target.write_text(json.dumps(data))
    with pytest.raises(SystemExit):
        simulation.load_scenarios(target)
