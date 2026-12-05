import json

from care_agent.partner.mcp_server import MCPServer


def req(method, params=None, rid=1):
    return {"jsonrpc": "2.0", "id": rid, "method": method,
            "params": params or {}}


def call(server, name, args=None):
    resp = server.handle(req("tools/call", {"name": name,
                                            "arguments": args or {}}))
    return resp["result"]


def test_initialize_and_tools_list():
    s = MCPServer()
    resp = s.handle(req("initialize"))
    assert resp["result"]["serverInfo"]["name"] == \
        "subscriber-care-partner-kit"
    resp = s.handle(req("tools/list"))
    names = {t["name"] for t in resp["result"]["tools"]}
    assert names == {"list_templates", "instantiate_template",
                     "route_message", "create_case", "get_case_count"}


def test_instantiate_via_mcp():
    s = MCPServer()
    out = call(s, "instantiate_template", {"template_id": "outage_credit"})
    body = json.loads(out["content"][0]["text"])
    assert out["isError"] is False and body["id"] == "outage_credit"


def test_create_case_via_mcp_dedupes():
    s = MCPServer()
    args = {"case_id": "M1", "subscriber_id": "SUB-1001",
            "action": "create_ticket", "payload": {"priority": "high"}}
    call(s, "create_case", args)
    call(s, "create_case", args)
    out = call(s, "get_case_count")
    body = json.loads(out["content"][0]["text"])
    assert body["executed_cases"] == 1


def test_denied_case_via_mcp_executes_nothing():
    s = MCPServer()
    args = {"case_id": "M2", "subscriber_id": "SUB-1001",
            "action": "apply_credit", "payload": {"amount": 10},
            "identity_verified": False}
    out = call(s, "create_case", args)
    body = json.loads(out["content"][0]["text"])
    assert body["status"] == "DENIED"
    assert s.kit.crm.api.executions == 0


def test_unknown_tool_and_method():
    s = MCPServer()
    out = call(s, "nope")
    assert out["isError"] is True
    resp = s.handle(req("bogus/method"))
    assert resp["error"]["code"] == -32601
