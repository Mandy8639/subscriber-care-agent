"""Idempotency tests: the same write submitted repeatedly — retries,
duplicate submissions, crash replays — executes exactly once."""

from care_agent.gate import Gate, WriteRequest, idempotency_key


def make(case="CASE-9"):
    return WriteRequest(case, "SUB-1006", "plan_change",
                        {"from_plan": "Start", "to_plan": "Unlimited"},
                        True)


def test_key_is_deterministic_and_payload_sensitive():
    a = idempotency_key("C1", "plan_change", {"to_plan": "Unlimited"})
    b = idempotency_key("C1", "plan_change", {"to_plan": "Unlimited"})
    c = idempotency_key("C1", "plan_change", {"to_plan": "Plus"})
    assert a == b and a != c


def test_duplicate_submission_executes_once():
    g = Gate()
    first = g.submit(make())
    second = g.submit(make())          # identical resubmission
    assert len(g.executions) == 1
    assert first.receipt["receipt_id"] == second.receipt["receipt_id"]


def test_retry_storm_executes_once():
    g = Gate()
    receipts = {g.submit(make()).receipt["receipt_id"]
                for _ in range(5)}
    assert len(g.executions) == 1
    assert len(receipts) == 1


def test_different_cases_are_separate_writes():
    g = Gate()
    g.submit(make("CASE-1"))
    g.submit(make("CASE-2"))
    assert len(g.executions) == 2
