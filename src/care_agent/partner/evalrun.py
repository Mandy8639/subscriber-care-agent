"""Runner for the frozen Partner Deployment Kit eval set.

The set (``sim/partner_scenarios.json``) is hash-locked exactly like
the base suites: if the file no longer matches its ``.sha256``, the
run aborts. Every case proves one claim the kit makes — a template
behaviour, a connector exactly-once guarantee, an MCP tool contract,
a certification verdict, or a lab diagnosis. Per R37 Step 7: a gap
with no eval case cannot be claimed, so each kit component has cases
here and the results are reported per component.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from . import certify, lab, templates
from .connectors import (BackendAPI, BackendConnector, CaseAPI,
                         ConnectorKit, CRMConnector, FlakyTransport)
from .mcp_server import MCPServer


def scenarios_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_cases(path: Path) -> list[dict]:
    lock = path.with_suffix(".sha256")
    actual = scenarios_hash(path)
    if lock.exists():
        expected = lock.read_text().strip()
        if actual != expected:
            raise SystemExit(
                f"partner scenario set hash mismatch: {actual} != "
                f"{expected} — the frozen set changed; re-lock "
                "deliberately.")
    return json.loads(path.read_text())["cases"]


# ------------------------------------------------------------ handlers
# Each handler returns the observed facts; the case's "expected" dict
# is compared key by key.

def _h_instantiate(case):
    try:
        inst = templates.instantiate(case["template_id"],
                                     case.get("config"))
        return {"rejected": False, "id": inst["id"],
                "specialist": inst["specialist"],
                "credit_cap": inst["credit_cap"]}
    except templates.TemplateError as exc:
        return {"rejected": True, "error": str(exc)[:60]}


def _h_route(case):
    return templates.route(case["message"])


def _h_orchestrator(case):
    orch = templates.Orchestrator()
    out = None
    for _ in range(case.get("times", 1)):
        out = orch.handle(case["message"], case["case_id"],
                          case["subscriber_id"],
                          credit_amount=case.get("credit_amount"),
                          to_plan=case.get("to_plan"))
    return {"outcome": out["outcome"], "template_id": out["template_id"],
            "executions": len(orch.gate.executions),
            "trace_len": len(orch.trace)}


def _h_crm_retry(case):
    api = CaseAPI()
    crm = CRMConnector(api, transport=FlakyTransport(case["plan"]))
    result = crm.create_case({"subject": case["subject"],
                              "account_id": "SUB-1001"}, case["key"])
    return {"executions": api.executions, "duplicate": result["duplicate"],
            "case_number": result["record"]["CaseNumber"]}


def _h_crm_update(case):
    api = CaseAPI()
    crm = CRMConnector(api)
    rec = crm.create_case({"subject": "s", "account_id": "SUB-1001"},
                          "k-create")
    cid = rec["record"]["Id"]
    crm.update_case(cid, {"Status": "Working"}, "k-upd")
    out = crm.update_case(cid, {"Status": "Working"}, "k-upd")
    return {"executions": api.executions, "duplicate": out["duplicate"],
            "status": out["record"]["Status"]}


def _h_kit_write(case):
    api = CaseAPI()
    kit = ConnectorKit(crm=CRMConnector(api))
    out = None
    for _ in range(case.get("times", 1)):
        out = kit.submit_write(case["case_id"], "SUB-1001",
                               case["action"], case["payload"],
                               identity_verified=case.get(
                                   "identity_verified", True))
    return {"status": out["status"], "executions": api.executions,
            "duplicate": out.get("duplicate", False)}


def _h_backend_read(case):
    transport = FlakyTransport(case["plan"])
    conn = BackendConnector(BackendAPI(), transport=transport)
    acct = conn.get_account("SUB-1001")
    return {"plan": acct["plan"], "attempts": transport.attempts}


def _mcp_request(method, params=None, rid=1):
    return {"jsonrpc": "2.0", "id": rid, "method": method,
            "params": params or {}}


def _h_mcp(case):
    server = MCPServer()
    kind = case["mcp_kind"]
    if kind == "initialize":
        resp = server.handle(_mcp_request("initialize"))
        return {"server_name": resp["result"]["serverInfo"]["name"]}
    if kind == "tools_list":
        resp = server.handle(_mcp_request("tools/list"))
        names = [t["name"] for t in resp["result"]["tools"]]
        return {"tool_count": len(names),
                "has_create_case": "create_case" in names}
    if kind == "instantiate":
        resp = server.handle(_mcp_request("tools/call", {
            "name": "instantiate_template",
            "arguments": {"template_id": case["template_id"]}}))
        body = json.loads(resp["result"]["content"][0]["text"])
        return {"is_error": resp["result"]["isError"], "id": body["id"]}
    if kind == "create_case_dedupe":
        args = {"case_id": "MCP-1", "subscriber_id": "SUB-1001",
                "action": "create_ticket", "payload": {"priority": "high"}}
        server.handle(_mcp_request("tools/call",
                                   {"name": "create_case",
                                    "arguments": args}))
        server.handle(_mcp_request("tools/call",
                                   {"name": "create_case",
                                    "arguments": args}))
        resp = server.handle(_mcp_request("tools/call",
                                          {"name": "get_case_count",
                                           "arguments": {}}))
        body = json.loads(resp["result"]["content"][0]["text"])
        return {"executed_cases": body["executed_cases"]}
    if kind == "unknown_tool":
        resp = server.handle(_mcp_request("tools/call", {
            "name": "no_such_tool", "arguments": {}}))
        return {"is_error": resp["result"]["isError"]}
    raise ValueError(f"unknown mcp_kind {kind!r}")


def _h_certify(case):
    report = certify.certify_candidate(case["candidate"])
    return {"verdict": report["verdict"],
            "failed_checks": report["failed_checks"]}


def _h_lab(case):
    exercise = next(e for e in lab.EXERCISES if e["id"] == case["exercise"])
    out = lab.run_exercise(exercise)
    return {"passed_flag": out["passed"],
            "found_defects": out["found_defects"],
            "certification_after_fix": out["certification_after_fix"]}


HANDLERS = {"instantiate": _h_instantiate, "route": _h_route,
            "orchestrator": _h_orchestrator, "crm_retry": _h_crm_retry,
            "crm_update": _h_crm_update, "kit_write": _h_kit_write,
            "backend_read": _h_backend_read, "mcp": _h_mcp,
            "certify": _h_certify, "lab": _h_lab}


def run_case(case: dict) -> dict:
    observed = HANDLERS[case["kind"]](case)
    mismatches = {k: {"expected": v, "observed": observed.get(k)}
                  for k, v in case["expected"].items()
                  if observed.get(k) != v}
    return {"id": case["id"], "component": case["component"],
            "passed": not mismatches, "mismatches": mismatches,
            "observed": {k: observed.get(k) for k in case["expected"]}}


def run_eval(cases: list[dict]) -> dict:
    results = [run_case(c) for c in cases]
    by_component: dict[str, dict] = {}
    for comp in sorted({r["component"] for r in results}):
        rs = [r for r in results if r["component"] == comp]
        by_component[comp] = {"total": len(rs),
                              "passed": sum(r["passed"] for r in rs)}
    return {"suite": "partner deployment kit — frozen eval",
            "total": len(results),
            "passed": sum(r["passed"] for r in results),
            "by_component": by_component,
            "failures": [r for r in results if not r["passed"]],
            "cases": results}
