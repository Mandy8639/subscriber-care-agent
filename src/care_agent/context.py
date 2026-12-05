"""Context assembly + per-turn telemetry (latency / token / cost).

Every agent turn assembles the context a model call would carry:
system preamble, subscriber context, the memory view, retrieved KB
articles, conversation history, and the current message. This module
builds that context explicitly, counts its tokens, and prices it —
so "improve inference costs" is a measurement, not an adjective.

Two assembly modes run over the identical frozen suites:

- **full** — every current memory entry in full, top-3 retrieved
  articles with full bodies, the whole conversation history.
- **trimmed** — only the memory entries relevant to this turn's
  intent (compact rendering), the top-1 article's facts only, and
  the last two history turns.

The optimisation claim is exactly what the harness measures: the
trimmed mode's mean context tokens and modelled cost per
conversation, at the pass-rates the frozen suites report for each
mode. If trimming ever costs a pass, the suites show it.

Honesty notes:
- Token counts are real counts of the assembled strings, using the
  repo's word tokenizer (the same tokeniser family the voice-sim
  channel uses). They are not a vendor BPE count.
- Cost uses a stated price point (small hosted model class:
  $0.15 / 1M input tokens, $0.60 / 1M output tokens).
- Latency is a *modelled* estimate from token counts at stated
  rates (prefill 10,000 tok/s, decode 80 tok/s) — there is no live
  model call in this deterministic engine. Real wall-clock time is
  deliberately NOT recorded: the frozen results must stay
  byte-reproducible, and a local CPU timing would measure the
  sandbox, not the system.
"""

from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[A-Za-z0-9$%.']+")

INPUT_USD_PER_MTOK = 0.15
OUTPUT_USD_PER_MTOK = 0.60
PREFILL_TOK_PER_S = 10_000.0
DECODE_TOK_PER_S = 80.0

SYSTEM_PREAMBLE = (
    "You are the subscriber-care agent for NorthPeak Wireless. "
    "Answer from the knowledge base and the subscriber's account "
    "only. Cite the article you used. Propose account writes for "
    "approval; never execute a write directly. Abstain when the "
    "knowledge base does not cover the question.")

# Which memory keys a turn's intent may need. Task state is always
# relevant — a subscriber asking anything may be following up.
INTENT_MEMORY_KEYS = {
    "roaming": {"travel_destination", "contact_preference"},
    "qa": {"travel_destination", "contact_preference"},
    "device_damage": {"contact_preference"},
    "plan_change": set(),
    "credit_write": set(),
    "credit_info": set(),
}
ALWAYS_KEYS = {"task:device_repair", "task:plan_change",
               "task:outage_credit"}


def count_tokens(text: str) -> int:
    return len(_TOKEN_RE.findall(text))


def _render_entry_full(e: dict) -> str:
    return (f"- memory[{e['key']}] ({e['kind']}, stated "
            f"{e['stated_on']}, session {e['session']}): "
            f"{e['value']}")


def _render_entry_compact(e: dict) -> str:
    v = e["value"]
    if e["key"] == "travel_destination":
        return f"- travel: {v['destination']}"
    if e["key"] == "contact_preference":
        return f"- contact via: {v['preference']}"
    return f"- {e['key']}: {v.get('summary', v)}"


def relevant_memory(entries: list[dict], intent: str) -> list[dict]:
    """The trimmed memory view: entries this turn may actually use."""
    keys = INTENT_MEMORY_KEYS.get(intent, set())
    return [e for e in entries
            if e["key"] in keys or e["key"] in ALWAYS_KEYS]


def assemble(mode: str, ctx: dict, memory_entries: list[dict],
             articles: list, history: list[str], message: str,
             intent: str) -> tuple[str, list[dict]]:
    """Return (context_string, memory_view_the_agent_may_use)."""
    parts = [SYSTEM_PREAMBLE,
             f"Subscriber: plan {ctx['plan']}, tenure "
             f"{ctx['tenure_months']} months, usage "
             f"{ctx['usage_gb']} GB."]
    if mode == "full":
        view = list(memory_entries)
        parts += [_render_entry_full(e) for e in view]
        for art, _score in articles[:3]:
            parts.append(f"[{art['id']}] {art['title']}: {art['body']}")
        parts += [f"Subscriber earlier: {h}" for h in history]
    else:  # trimmed
        view = relevant_memory(memory_entries, intent)
        parts += [_render_entry_compact(e) for e in view]
        if articles:
            art = articles[0][0]
            facts = "; ".join(f"{k}={v}"
                              for k, v in art["facts"].items())
            parts.append(f"[{art['id']}] {art['title']}: {facts}")
        parts += [f"Subscriber earlier: {h}" for h in history[-2:]]
    parts.append(f"Subscriber now: {message}")
    return "\n".join(parts), view


class Telemetry:
    """Per-conversation accumulator: tokens, modelled latency/cost.
    Fully deterministic — same inputs, same numbers, every run."""

    def __init__(self):
        self.turns: list[dict] = []

    def record(self, context: str, answer: str) -> dict:
        ct = count_tokens(context)
        at = count_tokens(answer)
        est_ms = (ct / PREFILL_TOK_PER_S + at / DECODE_TOK_PER_S) \
            * 1000.0
        cost = (ct * INPUT_USD_PER_MTOK
                + at * OUTPUT_USD_PER_MTOK) / 1_000_000
        rec = {"context_tokens": ct, "answer_tokens": at,
               "est_latency_ms": round(est_ms, 2),
               "est_cost_usd": round(cost, 6)}
        self.turns.append(rec)
        return rec

    def finish(self) -> dict:
        return self.summary()

    def summary(self) -> dict:
        return {
            "turns": len(self.turns),
            "context_tokens": sum(t["context_tokens"]
                                  for t in self.turns),
            "answer_tokens": sum(t["answer_tokens"]
                                 for t in self.turns),
            "est_latency_ms": round(sum(t["est_latency_ms"]
                                        for t in self.turns), 2),
            "est_cost_usd": round(sum(t["est_cost_usd"]
                                      for t in self.turns), 6),
        }
