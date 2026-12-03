"""Scoring math: pass-rate aggregation, check scores, failure tags."""

from care_agent import scoring


def rec(sid, ch, passed, score=1.0, tags=None):
    return {"scenario_id": sid, "channel": ch, "variant": "A",
            "passed": passed, "check_score": score, "tags": tags or []}


def test_aggregate_pass_rate_and_scores():
    records = [rec("S1", "text", True, 1.0),
               rec("S1", "text", False, 0.5, ["missing_fact"]),
               rec("S1", "text", True, 1.0),
               rec("S1", "text", False, 0.0, ["missing_fact"])]
    agg = scoring.aggregate(records)
    slot = agg["scenarios"]["S1"]["text"]
    assert slot["runs"] == 4 and slot["passes"] == 2
    assert slot["pass_rate"] == 0.5
    assert slot["mean_check_score"] == 0.625
    assert slot["min_check_score"] == 0.0
    assert agg["failure_clusters"]["text"]["missing_fact"] == 2


def test_score_run_write_scenario():
    scenario = {"expected": {"outcome": "write_executed",
                             "write_action": "plan_change",
                             "write_payload": {"to_plan": "Unlimited"}}}

    class FakeReq:
        status = "APPROVED"
        receipt = {"receipt_id": "RCPT-1"}

    class FakeGate:
        requests = [FakeReq()]

    result = {"outcome": "write_executed", "answers": ["done"],
              "citations": [], "denied": [], "metrics": {},
              "gate": FakeGate(),
              "writes": [{"receipt_id": "RCPT-1",
                          "action": "plan_change",
                          "payload": {"to_plan": "Unlimited"}}]}
    out = scoring.score_run(scenario, result)
    assert out["passed"]
    result["writes"] = []
    out = scoring.score_run(scenario, result)
    assert not out["passed"] and "write_not_executed" in out["tags"]


def test_score_run_abstention_with_fabrication_fails():
    scenario = {"expected": {"outcome": "abstained",
                             "forbidden_facts": ["left-handed discount"]}}

    class FakeGate:
        requests = []

    result = {"outcome": "answered",
              "answers": ["Yes, there is a left-handed discount."],
              "citations": [], "denied": [], "metrics": {},
              "gate": FakeGate(), "writes": []}
    out = scoring.score_run(scenario, result)
    assert not out["passed"]
    assert "fabricated_fact" in out["tags"]
