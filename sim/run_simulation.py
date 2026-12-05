#!/usr/bin/env python3
"""Run the frozen simulation suites and write results.

Usage: python sim/run_simulation.py [--runs 8] [--out sim/results.json]

Runs, over the identical frozen sets:
  - the original 26-scenario suite in both context modes
    ("full" and "trimmed") — the trimmed run is the headline
    result, the full run is the before/after baseline for the
    context-trimming optimisation;
  - the frozen memory suite (sim/memory_scenarios.json) in both
    modes, proving the persistent-memory capabilities.

Writes the results JSON and refreshes the demo snapshot in docs/.
Both scenario sets are hash-locked: if a set no longer matches its
.sha256 the run aborts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from care_agent import simulation  # noqa: E402


def _pct_delta(before: float, after: float) -> float:
    if not before:
        return 0.0
    return round((after - before) / before * 100, 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=8,
                    help="runs per scenario per channel (default 8)")
    ap.add_argument("--out", default="sim/results.json")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    scen_path = root / "sim" / "scenarios.json"
    mem_path = root / "sim" / "memory_scenarios.json"
    scenarios = simulation.load_scenarios(scen_path)
    mem_scenarios = simulation.load_scenarios(mem_path)

    full = simulation.run_simulation(scenarios,
                                     runs_per_scenario=args.runs,
                                     context_mode="full")
    trimmed = simulation.run_simulation(scenarios,
                                        runs_per_scenario=args.runs,
                                        context_mode="trimmed")
    mem_full = simulation.run_memory_simulation(
        mem_scenarios, runs_per_scenario=args.runs,
        context_mode="full")
    mem_trim = simulation.run_memory_simulation(
        mem_scenarios, runs_per_scenario=args.runs,
        context_mode="trimmed")

    results = dict(trimmed)
    results["memory_suite"] = mem_trim
    results["memory_suite"]["meta"] = {
        "scenario_set_sha256": simulation.scenarios_hash(mem_path)}
    results["context_modes"] = {
        "full": {"headline": full["headline"],
                 "telemetry": full["telemetry"]},
        "trimmed": {"headline": trimmed["headline"],
                    "telemetry": trimmed["telemetry"]},
        "memory_full": {"headline": mem_full["headline"],
                        "telemetry": mem_full["telemetry"]},
        "memory_trimmed": {"headline": mem_trim["headline"],
                           "telemetry": mem_trim["telemetry"]},
    }
    tf, tt = full["telemetry"], trimmed["telemetry"]
    results["telemetry_comparison"] = {
        "suite": "original 26 scenarios + memory suite, both modes",
        "mean_context_tokens_per_turn": {
            "full": tf["mean_context_tokens_per_turn"],
            "trimmed": tt["mean_context_tokens_per_turn"],
            "delta_pct": _pct_delta(
                tf["mean_context_tokens_per_turn"],
                tt["mean_context_tokens_per_turn"])},
        "mean_est_cost_usd_per_conversation": {
            "full": tf["mean_est_cost_usd_per_conversation"],
            "trimmed": tt["mean_est_cost_usd_per_conversation"],
            "delta_pct": _pct_delta(
                tf["mean_est_cost_usd_per_conversation"],
                tt["mean_est_cost_usd_per_conversation"])},
        "mean_est_latency_ms_per_turn": {
            "full": tf["mean_est_latency_ms_per_turn"],
            "trimmed": tt["mean_est_latency_ms_per_turn"],
            "delta_pct": _pct_delta(
                tf["mean_est_latency_ms_per_turn"],
                tt["mean_est_latency_ms_per_turn"])},
        "pass_rates": {
            "full": {"text": full["headline"]["text"]["pass_rate"],
                     "voice_sim":
                         full["headline"]["voice_sim"]["pass_rate"]},
            "trimmed": {
                "text": trimmed["headline"]["text"]["pass_rate"],
                "voice_sim":
                    trimmed["headline"]["voice_sim"]["pass_rate"]}},
        "memory_pass_rates": {
            "full": {"text": mem_full["headline"]["text"]["pass_rate"],
                     "voice_sim":
                         mem_full["headline"]["voice_sim"]["pass_rate"]},
            "trimmed": {
                "text": mem_trim["headline"]["text"]["pass_rate"],
                "voice_sim":
                    mem_trim["headline"]["voice_sim"]["pass_rate"]}},
        "model": ("tokens counted on assembled context with the "
                  "repo word tokenizer; cost at $0.15/1M input + "
                  "$0.60/1M output tokens; latency modelled at "
                  "10,000 tok/s prefill, 80 tok/s decode"),
    }

    out_path = root / args.out
    simulation.write_results(results, out_path, scen_path)
    snapshot = root / "docs" / "snapshot.json"
    snapshot.write_text(out_path.read_text())
    # Preserve the Partner Deployment Kit block (written by
    # sim/run_partner_eval.py) in the demo snapshot.
    partner_results = root / "sim" / "partner_results.json"
    if partner_results.exists():
        snap = json.loads(snapshot.read_text())
        snap["partner_kit"] = json.loads(partner_results.read_text())
        snapshot.write_text(json.dumps(snap, indent=2) + "\n")

    h = results["headline"]
    print(f"original suite: scenarios={results['config']['scenarios']} "
          f"runs/scenario={args.runs} "
          f"total={results['config']['total_runs']} (trimmed mode)")
    print(f"  text      pass-rate {h['text']['pass_rate']:.3f} "
          f"({h['text']['passes']}/{h['text']['runs']})")
    print(f"  voice_sim pass-rate {h['voice_sim']['pass_rate']:.3f} "
          f"({h['voice_sim']['passes']}/{h['voice_sim']['runs']})")
    mh = mem_trim["headline"]
    print(f"memory suite: scenarios={mem_trim['config']['scenarios']} "
          f"total={mem_trim['config']['total_runs']} (trimmed mode)")
    print(f"  text      pass-rate {mh['text']['pass_rate']:.3f} "
          f"({mh['text']['passes']}/{mh['text']['runs']})")
    print(f"  voice_sim pass-rate {mh['voice_sim']['pass_rate']:.3f} "
          f"({mh['voice_sim']['passes']}/{mh['voice_sim']['runs']})")
    tc = results["telemetry_comparison"]
    print("context tokens/turn: "
          f"full {tc['mean_context_tokens_per_turn']['full']} -> "
          f"trimmed {tc['mean_context_tokens_per_turn']['trimmed']} "
          f"({tc['mean_context_tokens_per_turn']['delta_pct']:+.2f}%)")
    print(f"exactly-once violations: "
          f"{results['exactly_once_violations']}")
    print(f"wrote {out_path} and {snapshot}")


if __name__ == "__main__":
    main()
