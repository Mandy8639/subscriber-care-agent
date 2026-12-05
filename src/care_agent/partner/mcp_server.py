"""MCP server exposing the Partner Deployment Kit tools.

A real Model Context Protocol server over JSON-RPC (stdlib only, no
third-party dependency): it answers ``initialize``, ``tools/list``
and ``tools/call`` and speaks newline-delimited JSON-RPC on stdio
when run as ``python -m care_agent.partner.mcp_server``.

Tools:
- ``list_templates``       — the template registry.
- ``instantiate_template`` — validated config-driven instantiation.
- ``route_message``        — orchestrator routing decision.
- ``create_case``          — a CRM case write through the approval
  gate + idempotent connector (denied writes never reach the CRM).
- ``get_case_count``       — how many real case writes executed.

The server holds one ConnectorKit, so duplicate ``create_case``
calls with the same payload return the original case record.
"""

from __future__ import annotations

import json
import sys

from . import templates
from .connectors import ConnectorKit

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "subscriber-care-partner-kit", "version": "1.0.0"}

TOOLS = [
    {"name": "list_templates",
     "description": "List the reusable care-agent templates in the kit.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "instantiate_template",
     "description": "Instantiate a template with partner config "
                    "overrides (validated; invalid config errors).",
     "inputSchema": {"type": "object",
                     "properties": {
                         "template_id": {"type": "string"},
                         "config": {"type": "object"}},
                     "required": ["template_id"]}},
    {"name": "route_message",
     "description": "Return the orchestrator routing decision "
                    "(intent -> specialist template) for a message.",
     "inputSchema": {"type": "object",
                     "properties": {"message": {"type": "string"}},
                     "required": ["message"]}},
    {"name": "create_case",
     "description": "Propose a gated CRM case write (human-approval "
                    "policy + idempotency key). Denied writes never "
                    "reach the CRM connector.",
     "inputSchema": {"type": "object",
                     "properties": {
                         "case_id": {"type": "string"},
                         "subscriber_id": {"type": "string"},
                         "action": {"type": "string"},
                         "payload": {"type": "object"},
                         "identity_verified": {"type": "boolean"}},
                     "required": ["case_id", "subscriber_id", "action",
                                  "payload"]}},
    {"name": "get_case_count",
     "description": "Number of real case writes executed so far.",
     "inputSchema": {"type": "object", "properties": {}}},
]


class MCPServer:
    def __init__(self, kit: ConnectorKit | None = None):
        self.kit = kit or ConnectorKit()

    # -- tool implementations ----------------------------------------
    def _call_tool(self, name: str, args: dict) -> dict:
        if name == "list_templates":
            return {"templates": templates.list_templates()}
        if name == "instantiate_template":
            return templates.instantiate(args["template_id"],
                                         args.get("config"))
        if name == "route_message":
            return templates.route(args["message"])
        if name == "create_case":
            return self.kit.submit_write(
                args["case_id"], args["subscriber_id"], args["action"],
                args["payload"],
                args.get("identity_verified", True))
        if name == "get_case_count":
            return {"executed_cases": self.kit.crm.api.executions}
        raise ValueError(f"unknown tool {name!r}")

    # -- JSON-RPC ------------------------------------------------------
    def handle(self, request: dict) -> dict | None:
        method = request.get("method")
        rid = request.get("id")
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rid,
                    "result": {"tools": TOOLS}}
        if method == "tools/call":
            params = request.get("params") or {}
            try:
                result = self._call_tool(params.get("name"),
                                         params.get("arguments") or {})
            except Exception as exc:  # surfaced as an MCP tool error
                return {"jsonrpc": "2.0", "id": rid, "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True}}
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text",
                             "text": json.dumps(result)}],
                "isError": False}}
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32601, "message": f"method not found: {method}"}}


def main() -> None:  # pragma: no cover - stdio loop
    server = MCPServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        response = server.handle(json.loads(line))
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":  # pragma: no cover
    main()
