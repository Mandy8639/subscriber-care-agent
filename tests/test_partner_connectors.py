import pytest

from care_agent.partner.connectors import (BackendAPI, BackendConnector,
                                           CaseAPI, ConnectorKit,
                                           CRMConnector, FlakyTransport,
                                           TransientError)


def test_create_case_idempotent_by_key():
    api = CaseAPI()
    crm = CRMConnector(api)
    r1 = crm.create_case({"subject": "s", "account_id": "SUB-1001"}, "k1")
    r2 = crm.create_case({"subject": "s", "account_id": "SUB-1001"}, "k1")
    assert r1["duplicate"] is False and r2["duplicate"] is True
    assert api.executions == 1
    assert r1["record"]["Id"] == r2["record"]["Id"]


@pytest.mark.parametrize("plan", [
    ["timeout_after_write"],
    ["timeout_after_write", "timeout_after_write"],
    ["drop", "unavailable", "timeout_after_write"],
    ["drop", "drop"],
])
def test_retries_under_flaky_transport_execute_once(plan):
    api = CaseAPI()
    crm = CRMConnector(api, transport=FlakyTransport(plan))
    out = crm.create_case({"subject": "s", "account_id": "SUB-1001"}, "k")
    assert out["record"]["CaseNumber"] == "10001"
    assert api.executions == 1


def test_retries_exhausted_raise():
    api = CaseAPI()
    crm = CRMConnector(api, transport=FlakyTransport(["drop"] * 9),
                       max_retries=2)
    with pytest.raises(TransientError):
        crm.create_case({"subject": "s"}, "k")
    assert api.executions == 0


def test_update_case_idempotent():
    api = CaseAPI()
    crm = CRMConnector(api)
    rec = crm.create_case({"subject": "s"}, "kc")
    cid = rec["record"]["Id"]
    crm.update_case(cid, {"Status": "Working"}, "ku")
    out = crm.update_case(cid, {"Status": "Working"}, "ku")
    assert out["duplicate"] is True
    assert api.executions == 2


def test_kit_denied_write_never_reaches_connector():
    api = CaseAPI()
    kit = ConnectorKit(crm=CRMConnector(api))
    out = kit.submit_write("C1", "SUB-1001", "apply_credit",
                           {"amount": 10}, identity_verified=False)
    assert out["status"] == "DENIED"
    assert api.executions == 0


def test_kit_write_twice_executes_once():
    api = CaseAPI()
    kit = ConnectorKit(crm=CRMConnector(api))
    kit.submit_write("C2", "SUB-1001", "create_ticket", {"priority": "hi"})
    out = kit.submit_write("C2", "SUB-1001", "create_ticket",
                           {"priority": "hi"})
    assert out["duplicate"] is True
    assert api.executions == 1


def test_backend_read_retries_transient():
    transport = FlakyTransport(["unavailable", "drop"])
    conn = BackendConnector(BackendAPI(), transport=transport)
    acct = conn.get_account("SUB-1002")
    assert acct["plan"] == "Start"
    assert transport.attempts == 3
