# Partner Deployment Kit — partner guide

The kit turns the subscriber-care agent into reusable deployment
assets: **templates** you instantiate with your own config,
**connectors** you point at your CRM and back-end, an **MCP server**
exposing the kit's tools, a **certification suite** you must pass
before go-live, and a **sandbox lab** to practise debugging on.

Everything here is deterministic and synthetic — no model calls, no
real customer data, $0 to run. It models the *shape* of a partner
deployment so the safety properties (gated writes, exactly-once
execution, grounded answers) can be practised and proved locally.

## Quick start

```bash
python partner/sample_code.py          # the 3-step tour below
python -m pytest -q                    # full test suite
python sim/run_partner_eval.py         # frozen kit eval (27 cases)
python -m care_agent.partner.mcp_server   # MCP server on stdio
```

## 1. Templates

| Template | Specialist | Handles | May propose |
| --- | --- | --- | --- |
| `billing_dispute` | billing | credit requests, billing questions | `apply_credit`, `create_ticket`, `add_note` |
| `outage_credit` | network | connectivity, speed, outage credits | `apply_credit`, `create_ticket` |
| `plan_change` | plan | plan switches, usage | `plan_change`, `add_note` |

Instantiate with validated overrides (`credit_cap`, `kb_scope`,
`allowed_actions`, `escalation`, `partner_name`). Invalid config —
an over-policy credit cap, an unknown KB article, a disallowed
action — is **rejected at instantiation**, not discovered in
production. The **orchestrator** routes each message to exactly one
specialist template (multi-agent design: router + specialists, one
shared approval gate).

## 2. Connectors

- **CRM / case management** — a Salesforce-shaped case API
  (`Subject`/`Status`/`AccountId`/`Origin`). Writes are idempotent:
  the server keys them by idempotency key, so a retry returns the
  original record.
- **Back-end API** — account/billing reads with retry on transient
  failures.
- **Failure model** — the transport between client and server can
  drop requests, return 503s, and time out *after* the server
  processed a write. The client retries with the **same** idempotency
  key; the frozen eval proves exactly one execution under every
  failure pattern.
- **Gate first** — no write reaches the CRM unless the approval
  policy approved it (verified identity, allowlisted action, credit
  cap). A denied write produces zero connector calls.

## 3. MCP server

`python -m care_agent.partner.mcp_server` serves JSON-RPC MCP on
stdio (`initialize` / `tools/list` / `tools/call`), stdlib only.
Tools: `list_templates`, `instantiate_template`, `route_message`,
`create_case` (gated + idempotent), `get_case_count`.

## 4. Certification (pre-go-live)

Run your candidate configuration through
`care_agent.partner.certify.run_certification([...])`. Five
executable probes: config validity, credit-cap policy, grounded KB
scope, gated writes, idempotent writes. **SHIP requires every check
to pass**; anything else is HOLD with the failed checks named. The
report is the artefact for your go-live review.

## 5. Lab + sandbox

See [LAB_GUIDE.md](LAB_GUIDE.md). Four guided exercises on sandbox
tenants with seeded defects (raised credit cap, disabled gate,
non-idempotent connector, stale KB + emptied scope): diagnose with
executable probes, apply the documented fix, re-certify.

## Honest scope

- This kit is a **project artefact**: it is not a Talkdesk product,
  does not integrate with Talkdesk (or any named CCaaS platform),
  and implies no employment or partnership with any platform vendor.
- The lab is a runnable training artefact built as project work —
  it is not evidence of training delivered to real external
  engineers.
- The CRM and back-end are in-memory mocks with synthetic data;
  the failure transport is simulated, not measured from a live
  integration.
