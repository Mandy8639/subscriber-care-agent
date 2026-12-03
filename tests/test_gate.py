"""Gate tests: approval policy, RBAC identity, denial paths."""

from care_agent.gate import Gate, WriteRequest


def req(action="plan_change", payload=None, verified=True,
        case="CASE-1", sub="SUB-1006"):
    return WriteRequest(case, sub, action,
                        payload or {"from_plan": "Start",
                                    "to_plan": "Unlimited"}, verified)


def test_approved_write_executes():
    g = Gate()
    r = g.submit(req())
    assert r.status == "APPROVED"
    assert r.receipt is not None
    assert len(g.executions) == 1


def test_unverified_identity_denied():
    g = Gate()
    r = g.submit(req(verified=False))
    assert r.status == "DENIED"
    assert "identity" in r.decision_reason
    assert g.executions == []


def test_credit_above_cap_denied():
    g = Gate()
    r = g.submit(req(action="apply_credit", payload={"amount": 60}))
    assert r.status == "DENIED"
    assert g.executions == []


def test_credit_at_cap_approved():
    g = Gate()
    r = g.submit(req(action="apply_credit", payload={"amount": 25}))
    assert r.status == "APPROVED"
    assert len(g.executions) == 1


def test_unknown_plan_denied():
    g = Gate()
    r = g.submit(req(payload={"from_plan": "Start",
                              "to_plan": "Platinum Ultra"}))
    assert r.status == "DENIED"


def test_action_not_on_allowlist_denied():
    g = Gate()
    r = g.submit(req(action="refund_everything", payload={}))
    assert r.status == "DENIED"


def test_unapproved_request_cannot_execute():
    g = Gate()
    r = req(verified=False)
    g.propose(r)
    g.decide(r)
    try:
        g.execute(r)
        raise AssertionError("execution of a DENIED request must raise")
    except PermissionError:
        pass
    assert g.executions == []


def test_audit_trail_records_all_events():
    g = Gate()
    g.submit(req())
    events = [e["event"] for e in g.audit]
    assert events == ["propose", "decide", "execute"]
