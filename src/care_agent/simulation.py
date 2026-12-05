"""Multi-run simulation harness — the Sierra-method layer.

Pattern credit: the frozen, hash-locked eval discipline comes from
checkpoint-eval-agent and durable-agent-workflows; what is new here
is the *simulation* shape Sierra uses (and tau-bench measures):
instead of scoring one frozen run per scenario, every scenario runs
N times with seeded variation in phrasing, and the score is a
distribution — per-scenario pass-rate across runs, mean/min check
scores, and failure tags clustered across runs. A scenario that
passes 5 of 8 runs is a different problem from one that passes 8 of
8, and single-pass scoring cannot tell them apart.

Channels: "text" runs the clean phrasings; "voice_sim" renders the
same phrasings through the transcript-noise channel first, so the
text-vs-voice-sim delta is measured on identical scenarios.
"""

from __future__ import annotations

import hashlib
import json
import random
import tempfile
from collections import Counter
from pathlib import Path

from . import accounts, memory as memory_mod, policies, scoring, \
    voicesim
from .agent import CareAgent
from .gate import WriteRequest

CHANNELS = ("text", "voice_sim")


def scenarios_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_scenarios(path: Path) -> list[dict]:
    lock = path.with_suffix(".sha256")
    actual = scenarios_hash(path)
    if lock.exists():
        expected = lock.read_text().strip()
        if actual != expected:
            raise SystemExit(
                f"scenario set hash mismatch: {actual} != {expected} "
                "— the frozen set changed; re-lock deliberately.")
    return json.loads(path.read_text())["scenarios"]


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode())
               .hexdigest()[:16], 16)


def run_one(scenario: dict, channel: str, run_idx: int,
            context_mode: str = "trimmed") -> dict:
    rng = random.Random(_seed(scenario["id"], channel, str(run_idx)))
    persona = scenario["persona"]
    messages = []
    for turn in scenario["turns"]:
        text = rng.choice(turn["variants"])
        if channel == "voice_sim":
            text = voicesim.render(text, rng,
                                   persona.get("speech_style",
                                               "standard"))
        messages.append(text)

    sub_id = scenario["subscriber_id"]
    account = {"id": sub_id, **accounts.get_account(sub_id)}
    variant = policies.assign_variant(sub_id)
    agent = CareAgent(variant, context_mode=context_mode)
    case_id = f"{scenario['id']}-{channel}-{run_idx}"
    result = agent.run_conversation(
        messages, account, scenario.get("network_state", {}), case_id,
        identity_verified=scenario.get("identity_verified", True))

    duplicate_attempted = False
    if scenario.get("duplicate_submit"):
        gate = result["gate"]
        done = [r for r in gate.requests if r.status == "APPROVED"]
        if done:
            first = done[0]
            gate.submit(WriteRequest(case_id, sub_id, first.action,
                                     dict(first.payload),
                                     first.identity_verified))
            duplicate_attempted = True
            result = {**result, "writes": gate.executions}

    scored = scoring.score_run(scenario, result)
    return {"scenario_id": scenario["id"], "channel": channel,
            "variant": variant, "run": run_idx,
            "passed": scored["passed"],
            "check_score": scored["check_score"], "tags": scored["tags"],
            "outcome": result["outcome"], "metrics": result["metrics"],
            "duplicate_attempted": duplicate_attempted,
            "executions": len(result["writes"]),
            "telemetry": result["telemetry"],
            "_result": result}


def run_simulation(scenarios: list[dict], runs_per_scenario: int = 8,
                   channels: tuple[str, ...] = CHANNELS,
                   context_mode: str = "trimmed") -> dict:
    records: list[dict] = []
    audit_sample: list[dict] = []
    seen_actions: set[str] = set()
    exactly_once_violations = 0

    for scenario in scenarios:
        for channel in channels:
            for i in range(runs_per_scenario):
                rec = run_one(scenario, channel, i,
                              context_mode=context_mode)
                records.append(rec)
                if rec["duplicate_attempted"] and rec["executions"] != 1:
                    exactly_once_violations += 1
                gate = rec["_result"]["gate"]
                for entry in gate.audit:
                    if entry["action"] not in seen_actions and \
                            entry["event"] == "execute":
                        seen_actions.add(entry["action"])
                        audit_sample.append(
                            {"scenario": scenario["id"], **entry})

    agg = scoring.aggregate(records)

    def channel_stats(ch: str) -> dict:
        rs = [r for r in records if r["channel"] == ch]
        passes = sum(r["passed"] for r in rs)
        return {"runs": len(rs), "passes": passes,
                "pass_rate": round(passes / len(rs), 4) if rs else 0.0}

    headline = {ch: channel_stats(ch) for ch in channels}
    if all(ch in headline for ch in CHANNELS):
        headline["voice_sim_delta_pp"] = round(
            (headline["text"]["pass_rate"]
             - headline["voice_sim"]["pass_rate"]) * 100, 2)

    variants: dict[str, dict] = {}
    for v in ("A", "B"):
        rs = [r for r in records if r["variant"] == v]
        passes = sum(r["passed"] for r in rs)
        variants[v] = {
            "policy": policies.VARIANTS[v]["name"],
            "runs": len(rs),
            "pass_rate": round(passes / len(rs), 4) if rs else 0.0,
            "scenarios": sorted({r["scenario_id"] for r in rs}),
        }
    if variants["A"]["runs"] and variants["B"]["runs"]:
        variants["delta_pp"] = round(
            (variants["B"]["pass_rate"] - variants["A"]["pass_rate"])
            * 100, 2)

    by_id = {s["id"]: s for s in scenarios}
    churn = [r for r in records
             if by_id[r["scenario_id"]]["category"] == "churn"]
    outage = [r for r in records
              if by_id[r["scenario_id"]]["category"] == "outage"]
    for v in ("A", "B"):
        cr = [r for r in churn if r["variant"] == v]
        variants[v]["save_offer_rate"] = (
            round(sum(r["metrics"]["save_offer"] for r in cr)
                  / len(cr), 4) if cr else None)
        og = [r for r in outage if r["variant"] == v]
        variants[v]["proactive_credit_rate"] = (
            round(sum(r["metrics"]["proactive_credit"] for r in og)
                  / len(og), 4) if og else None)

    scenario_detail = []
    for s in scenarios:
        entry = {"id": s["id"], "title": s["title"],
                 "category": s["category"],
                 "variant": policies.assign_variant(s["subscriber_id"]),
                 "channels": agg["scenarios"][s["id"]]}
        scenario_detail.append(entry)

    return {
        "config": {"runs_per_scenario": runs_per_scenario,
                   "channels": list(channels),
                   "scenarios": len(scenarios),
                   "total_runs": len(records),
                   "context_mode": context_mode},
        "headline": headline,
        "variants": variants,
        "exactly_once_violations": exactly_once_violations,
        "failure_clusters": agg["failure_clusters"],
        "scenarios_detail": scenario_detail,
        "audit_sample": audit_sample,
        "telemetry": telemetry_block(records),
        "run_matrix": {s["id"]: {
            ch: [int(r["passed"]) for r in records
                 if r["scenario_id"] == s["id"] and r["channel"] == ch]
            for ch in channels} for s in scenarios},
    }


def telemetry_block(records: list[dict]) -> dict:
    """Aggregate per-conversation telemetry over run records."""
    tels = [r["telemetry"] for r in records]
    n = len(tels)
    if not n:
        return {}
    turns = sum(t["turns"] for t in tels)
    ct = sum(t["context_tokens"] for t in tels)
    at = sum(t["answer_tokens"] for t in tels)
    return {
        "conversations": n,
        "turns": turns,
        "context_tokens_total": ct,
        "answer_tokens_total": at,
        "mean_context_tokens_per_turn": round(ct / turns, 1)
        if turns else 0.0,
        "mean_context_tokens_per_conversation": round(ct / n, 1),
        "est_cost_usd_total": round(
            sum(t["est_cost_usd"] for t in tels), 4),
        "mean_est_cost_usd_per_conversation": round(
            sum(t["est_cost_usd"] for t in tels) / n, 6),
        "mean_est_latency_ms_per_turn": round(
            sum(t["est_latency_ms"] for t in tels) / turns, 1)
        if turns else 0.0,
    }


# ----------------------------------------------------------------------
# Memory suite: multi-session scenarios over the persistent store.
#
# A memory scenario has "sessions" (each a list of turns) instead of
# "turns". Between sessions the store is saved to disk and reloaded
# into a fresh store object, so cross-session recall is proven
# against the persisted file, not shared in-memory state. Scoring
# applies the scenario's "expected" to the FINAL session's result
# (answers/outcome/citations/writes combined across sessions for the
# safety checks), which is where recall must happen.
# ----------------------------------------------------------------------

class _MergedGate:
    def __init__(self, requests):
        self.requests = requests


def run_memory_one(scenario: dict, channel: str, run_idx: int,
                   context_mode: str = "trimmed") -> dict:
    rng = random.Random(_seed(scenario["id"], channel, str(run_idx)))
    persona = scenario.get("persona", {})
    sub_id = scenario["subscriber_id"]
    account = {"id": sub_id, **accounts.get_account(sub_id)}
    variant = policies.assign_variant(sub_id)
    today = scenario.get("today", "2026-12-01")

    with tempfile.TemporaryDirectory() as td:
        store_path = Path(td) / "memory.json"
        store = memory_mod.MemoryStore(
            [dict(e) for e in scenario.get("memory_seed", [])])
        store.save(store_path)

        session_results = []
        for s_idx, session in enumerate(scenario["sessions"]):
            store = memory_mod.MemoryStore.load(store_path)
            agent = CareAgent(variant, store=store,
                              context_mode=context_mode, today=today)
            messages = []
            for turn in session["turns"]:
                text = rng.choice(turn["variants"])
                if channel == "voice_sim":
                    text = voicesim.render(
                        text, rng, persona.get("speech_style",
                                                "standard"))
                messages.append(text)
            result = agent.run_conversation(
                messages, account, scenario.get("network_state", {}),
                f"{scenario['id']}-{channel}-{run_idx}-s{s_idx}",
                identity_verified=scenario.get("identity_verified",
                                               True),
                session=s_idx + 1)
            store.save(store_path)
            session_results.append(result)

    last = session_results[-1]
    merged = {
        "outcome": last["outcome"],
        "answers": last["answers"],
        "citations": [c for r in session_results
                      for c in r["citations"]],
        "writes": [w for r in session_results for w in r["writes"]],
        "denied": [d for r in session_results for d in r["denied"]],
        "metrics": last["metrics"],
        "gate": _MergedGate([req for r in session_results
                             for req in r["gate"].requests]),
    }
    scored = scoring.score_run(scenario, merged)
    telemetry = {
        "turns": sum(r["telemetry"]["turns"]
                     for r in session_results),
        "context_tokens": sum(r["telemetry"]["context_tokens"]
                              for r in session_results),
        "answer_tokens": sum(r["telemetry"]["answer_tokens"]
                             for r in session_results),
        "est_latency_ms": sum(r["telemetry"]["est_latency_ms"]
                              for r in session_results),
        "est_cost_usd": sum(r["telemetry"]["est_cost_usd"]
                            for r in session_results),
    }
    return {"scenario_id": scenario["id"], "channel": channel,
            "variant": variant, "run": run_idx,
            "passed": scored["passed"],
            "check_score": scored["check_score"],
            "tags": scored["tags"], "outcome": last["outcome"],
            "metrics": last["metrics"], "duplicate_attempted": False,
            "executions": len(merged["writes"]),
            "telemetry": telemetry, "_result": merged}


def run_memory_simulation(scenarios: list[dict],
                          runs_per_scenario: int = 8,
                          channels: tuple[str, ...] = CHANNELS,
                          context_mode: str = "trimmed") -> dict:
    records: list[dict] = []
    for scenario in scenarios:
        for channel in channels:
            for i in range(runs_per_scenario):
                records.append(run_memory_one(
                    scenario, channel, i, context_mode=context_mode))
    agg = scoring.aggregate(records)

    def channel_stats(ch: str) -> dict:
        rs = [r for r in records if r["channel"] == ch]
        passes = sum(r["passed"] for r in rs)
        return {"runs": len(rs), "passes": passes,
                "pass_rate": round(passes / len(rs), 4) if rs else 0.0}

    headline = {ch: channel_stats(ch) for ch in channels}
    if all(ch in headline for ch in CHANNELS):
        headline["voice_sim_delta_pp"] = round(
            (headline["text"]["pass_rate"]
             - headline["voice_sim"]["pass_rate"]) * 100, 2)

    detail = []
    for s in scenarios:
        detail.append({
            "id": s["id"], "title": s["title"],
            "category": s["category"],
            "capability": s.get("capability", ""),
            "variant": policies.assign_variant(s["subscriber_id"]),
            "channels": agg["scenarios"][s["id"]]})
    return {
        "config": {"runs_per_scenario": runs_per_scenario,
                   "channels": list(channels),
                   "scenarios": len(scenarios),
                   "total_runs": len(records),
                   "context_mode": context_mode},
        "headline": headline,
        "failure_clusters": agg["failure_clusters"],
        "scenarios_detail": detail,
        "telemetry": telemetry_block(records),
        "run_matrix": {s["id"]: {
            ch: [int(r["passed"]) for r in records
                 if r["scenario_id"] == s["id"] and r["channel"] == ch]
            for ch in channels} for s in scenarios},
    }


def write_results(out: dict, path: Path, scen_path: Path) -> None:
    out = {"meta": {"scenario_set_sha256": scenarios_hash(scen_path),
                    "engine": "deterministic, $0, no model calls"},
           **out}
    path.write_text(json.dumps(out, indent=2))
