import pytest

from care_agent.partner import templates


def test_registry_has_three_templates():
    ids = {t["id"] for t in templates.list_templates()}
    assert ids == {"billing_dispute", "outage_credit", "plan_change"}


def test_instantiate_defaults_and_overrides():
    inst = templates.instantiate("billing_dispute",
                                 {"partner_name": "acme"})
    assert inst["credit_cap"] == 25
    assert inst["partner_name"] == "acme"
    inst2 = templates.instantiate("billing_dispute", {"credit_cap": 10})
    assert inst2["credit_cap"] == 10


@pytest.mark.parametrize("config", [
    {"credit_cap": 99}, {"credit_cap": -1}, {"bogus_key": 1},
    {"kb_scope": []}, {"kb_scope": ["KB-NOPE"]},
    {"allowed_actions": ["wire_money"]},
    {"allowed_actions": ["apply_credit"], "credit_cap": 0},
])
def test_instantiate_rejects_bad_config(config):
    with pytest.raises(templates.TemplateError):
        templates.instantiate("billing_dispute", config)


def test_instantiate_unknown_template():
    with pytest.raises(templates.TemplateError):
        templates.instantiate("nope")


def test_routing():
    assert templates.route("I want to change my plan")["template_id"] \
        == "plan_change"
    assert templates.route("there is an outage, no service")[
        "template_id"] == "outage_credit"
    assert templates.route("need a $5 credit for a billing error")[
        "template_id"] == "billing_dispute"


def test_orchestrator_gated_write_and_duplicate():
    orch = templates.Orchestrator()
    msg = "I was charged twice and need a $10 credit for this error"
    out = orch.handle(msg, "CASE-1", "SUB-1001", credit_amount=10)
    assert out["outcome"] == "write_executed"
    out2 = orch.handle(msg, "CASE-1", "SUB-1001", credit_amount=10)
    assert out2["outcome"] == "write_executed"
    assert len(orch.gate.executions) == 1  # exactly once


def test_orchestrator_denies_over_cap_credit():
    orch = templates.Orchestrator()
    out = orch.handle("need a $40 credit for this billing error",
                      "CASE-2", "SUB-1001", credit_amount=40)
    assert out["outcome"] == "write_denied"
    assert orch.gate.executions == []
