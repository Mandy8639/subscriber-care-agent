"""Partner Deployment Kit — the Talkdesk-shaped extension layer.

Turns the verified subscriber-care engine into reusable assets a
deployment partner can instantiate, connect, certify and practise on:

- ``templates``   — config-driven care-agent templates + a multi-agent
  orchestrator (router + specialist sub-agents).
- ``connectors``  — mock CRM / case-management + back-end API connector
  kit; every write is gated (human approval + idempotency key) and the
  transport simulates retries/timeouts to prove exactly-once.
- ``mcp_server``  — an MCP server (JSON-RPC, stdlib only) exposing the
  template/connector tools.
- ``certify``     — the partner pre-go-live certification suite:
  runnable checks, pass thresholds, ship/hold report.
- ``lab``         — sandbox tenants with seeded defects + guided
  debugging exercises (project work; not training delivered to real
  external engineers).
- ``evalrun``     — runner for the frozen, hash-locked partner eval
  set (``sim/partner_scenarios.json``).

Everything is deterministic, synthetic, $0, no model calls — the same
discipline as the base repo.
"""

__all__ = ["templates", "connectors", "mcp_server", "certify", "lab",
           "evalrun"]
