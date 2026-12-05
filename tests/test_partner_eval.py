from pathlib import Path

from care_agent.partner import evalrun

ROOT = Path(__file__).resolve().parent.parent
SCEN = ROOT / "sim" / "partner_scenarios.json"


def test_frozen_partner_eval_all_pass():
    cases = evalrun.load_cases(SCEN)
    assert len(cases) == 27
    out = evalrun.run_eval(cases)
    assert out["passed"] == out["total"] == 27
    assert out["by_component"] == {
        "certify": {"total": 4, "passed": 4},
        "connectors": {"total": 6, "passed": 6},
        "lab": {"total": 4, "passed": 4},
        "mcp": {"total": 5, "passed": 5},
        "templates": {"total": 8, "passed": 8},
    }


def test_hash_lock_detects_tampering(tmp_path):
    import json
    import shutil
    p = tmp_path / "partner_scenarios.json"
    shutil.copy(SCEN, p)
    (tmp_path / "partner_scenarios.sha256").write_text(
        (ROOT / "sim" / "partner_scenarios.sha256").read_text())
    data = json.loads(p.read_text())
    data["cases"] = data["cases"][:-1]  # silently drop a case
    p.write_text(json.dumps(data))
    try:
        evalrun.load_cases(p)
        raise AssertionError("hash lock should have aborted the load")
    except SystemExit:
        pass
