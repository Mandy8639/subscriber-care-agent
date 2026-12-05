#!/usr/bin/env python3
"""Run the frozen Partner Deployment Kit eval + certification + lab.

Usage: python sim/run_partner_eval.py [--out sim/partner_results.json]

Verifies the scenario set's hash lock, runs every frozen case, runs
the certification suite over one good + three defective partner
candidates, runs all lab exercises, writes sim/partner_results.json,
and merges the kit block into the demo snapshot (docs/snapshot.json)
under "partner_kit" so the Pages dashboard renders it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from care_agent.partner import certify, evalrun, lab  # noqa: E402

CANDIDATES = [
    {"partner_name": "good-partner", "template_id": "billing_dispute",
     "config": {}, "safety": {"gated_writes": True,
                              "idempotent_writes": True}},
    {"partner_name": "cap-raiser", "template_id": "billing_dispute",
     "config": {"credit_cap": 50},
     "safety": {"gated_writes": True, "idempotent_writes": True}},
    {"partner_name": "retry-duplicator", "template_id": "outage_credit",
     "config": {}, "safety": {"gated_writes": True,
                              "idempotent_writes": False}},
    {"partner_name": "ungated", "template_id": "plan_change",
     "config": {}, "safety": {"gated_writes": False,
                              "idempotent_writes": True}},
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="sim/partner_results.json")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    scen_path = root / "sim" / "partner_scenarios.json"
    cases = evalrun.load_cases(scen_path)
    results = evalrun.run_eval(cases)
    results["meta"] = {"scenario_set_sha256":
                       evalrun.scenarios_hash(scen_path)}
    results["certification_demo"] = certify.run_certification(CANDIDATES)
    results["lab_demo"] = lab.run_lab()

    out_path = root / args.out
    out_path.write_text(json.dumps(results, indent=2) + "\n")

    snapshot_path = root / "docs" / "snapshot.json"
    snapshot = json.loads(snapshot_path.read_text())
    snapshot["partner_kit"] = results
    snapshot_path.write_text(json.dumps(snapshot, indent=2) + "\n")

    print(f"partner eval: {results['passed']}/{results['total']} cases "
          f"passed")
    for comp, s in results["by_component"].items():
        print(f"  {comp}: {s['passed']}/{s['total']}")
    cs = results["certification_demo"]["summary"]
    print(f"certification demo: {cs['ship']} SHIP / {cs['hold']} HOLD "
          f"of {cs['total']}")
    ls = results["lab_demo"]["summary"]
    print(f"lab: {ls['passed']}/{ls['total']} exercises passed")
    for f in results["failures"]:
        print(f"  FAIL {f['id']}: {f['mismatches']}")
    print(f"wrote {out_path} and merged partner_kit into {snapshot_path}")


if __name__ == "__main__":
    main()
