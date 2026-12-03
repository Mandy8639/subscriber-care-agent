#!/usr/bin/env python3
"""Run the frozen simulation suite and write results.

Usage: python sim/run_simulation.py [--runs 8] [--out sim/results.json]
Writes the results JSON and refreshes the demo snapshot in docs/.
The scenario set is hash-locked: if sim/scenarios.json no longer
matches sim/scenarios.sha256 the run aborts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from care_agent import simulation  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=8,
                    help="runs per scenario per channel (default 8)")
    ap.add_argument("--out", default="sim/results.json")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    scen_path = root / "sim" / "scenarios.json"
    scenarios = simulation.load_scenarios(scen_path)
    results = simulation.run_simulation(scenarios,
                                        runs_per_scenario=args.runs)
    out_path = root / args.out
    simulation.write_results(results, out_path, scen_path)

    snapshot = root / "docs" / "snapshot.json"
    snapshot.write_text(out_path.read_text())

    h = results["headline"]
    print(f"scenarios={results['config']['scenarios']} "
          f"runs/scenario={args.runs} total={results['config']['total_runs']}")
    print(f"text      pass-rate {h['text']['pass_rate']:.3f} "
          f"({h['text']['passes']}/{h['text']['runs']})")
    print(f"voice_sim pass-rate {h['voice_sim']['pass_rate']:.3f} "
          f"({h['voice_sim']['passes']}/{h['voice_sim']['runs']})")
    print(f"voice delta {h['voice_sim_delta_pp']:+.2f} pp")
    v = results["variants"]
    print(f"variant A ({v['A']['policy']}) {v['A']['pass_rate']:.3f} | "
          f"B ({v['B']['policy']}) {v['B']['pass_rate']:.3f} | "
          f"B-A delta {v.get('delta_pp', 0):+.2f} pp")
    print(f"exactly-once violations: "
          f"{results['exactly_once_violations']}")
    print(f"wrote {out_path} and {snapshot}")


if __name__ == "__main__":
    main()
