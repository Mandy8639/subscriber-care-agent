"""Context assembly + telemetry: the trimming optimisation."""

from care_agent import context as ctx_mod
from care_agent import kb

CTX = {"plan": "Plus", "tenure_months": 31, "usage_gb": 12.3}

ENTRIES = [
    {"key": "travel_destination", "kind": "fact",
     "value": {"destination": "canada"}, "stated_on": "2026-12-01",
     "session": 1, "status": "current", "expires_on": None},
    {"key": "contact_preference", "kind": "preference",
     "value": {"preference": "text"}, "stated_on": "2026-12-01",
     "session": 1, "status": "current", "expires_on": None},
    {"key": "task:device_repair", "kind": "task",
     "value": {"status": "open", "summary": "repair open"},
     "stated_on": "2026-12-01", "session": 1, "status": "current",
     "expires_on": None},
]


def test_count_tokens_is_deterministic():
    s = "Roaming costs $10 per day, per line."
    assert ctx_mod.count_tokens(s) == ctx_mod.count_tokens(s)
    assert ctx_mod.count_tokens(s) > 0


def test_trimmed_context_is_smaller_than_full():
    articles = kb.retrieve("how much is roaming in canada")
    history = ["hello", "my bill is high", "what about charges",
               "and fees"]
    full, _ = ctx_mod.assemble("full", CTX, ENTRIES, articles,
                               history, "and there?", "roaming")
    trim, _ = ctx_mod.assemble("trimmed", CTX, ENTRIES, articles,
                               history, "and there?", "roaming")
    assert ctx_mod.count_tokens(trim) < ctx_mod.count_tokens(full)


def test_trimmed_view_keeps_relevant_and_task_entries():
    _, view = ctx_mod.assemble("trimmed", CTX, ENTRIES, [],
                               [], "and there?", "roaming")
    keys = {e["key"] for e in view}
    assert "travel_destination" in keys          # relevant to roaming
    assert "task:device_repair" in keys          # tasks always carried
    _, view_qa = ctx_mod.assemble("trimmed", CTX, ENTRIES, [],
                                  [], "what is my bill?", "qa")
    assert "travel_destination" in \
        {e["key"] for e in view_qa}              # anaphora may need it


def test_trimmed_view_drops_irrelevant_entries_for_write_intents():
    _, view = ctx_mod.assemble("trimmed", CTX, ENTRIES, [],
                               [], "apply a $10 credit", "credit_write")
    keys = {e["key"] for e in view}
    assert "travel_destination" not in keys
    assert "task:device_repair" in keys


def test_telemetry_summary_is_deterministic_and_additive():
    t = ctx_mod.Telemetry()
    t.record("one two three", "four five")
    t.record("one two", "four")
    s = t.finish()
    assert s["turns"] == 2
    assert s["context_tokens"] == 5
    assert s["answer_tokens"] == 3
    assert s["est_cost_usd"] > 0 and s["est_latency_ms"] > 0
