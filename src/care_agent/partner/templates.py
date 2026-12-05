"""Config-driven care-agent templates + multi-agent orchestrator.

A *template* is the reusable asset a partner deploys: the intents it
handles, the KB articles it may ground on, the write actions it may
propose, and its policy limits (goodwill-credit cap, escalation).
Partners instantiate a template with their own config overrides; the
instantiation is validated (unknown keys, out-of-range caps, unknown
KB articles and disallowed actions are rejected, never silently
accepted).

The *orchestrator* is the multi-agent design: a deterministic router
classifies the conversation with the base engine's classifier and
hands the turn to exactly one specialist sub-agent (billing, network,
plan). Each specialist is a template instance; specialists never write
directly — every write goes through the shared approval gate from
``care_agent.gate`` and executes exactly once.
"""

from __future__ import annotations

import copy

from .. import kb as kb_mod
from ..agent import classify
from ..gate import CREDIT_CAP, Gate, WriteRequest

# ---------------------------------------------------------------- registry

TEMPLATES: dict[str, dict] = {
    "billing_dispute": {
        "name": "Billing Dispute",
        "specialist": "billing",
        "intents": ["credit_write", "credit_info", "qa"],
        "kb_scope": ["KB-BILL-CYCLE", "KB-OVERAGE", "KB-CREDIT",
                     "KB-AUTOPAY"],
        "allowed_actions": ["apply_credit", "create_ticket", "add_note"],
        "credit_cap": CREDIT_CAP,
        "escalation": "billing_supervisor",
        "description": "Subscriber disputes a charge or asks for a "
                       "goodwill credit; credits are gated and capped.",
    },
    "outage_credit": {
        "name": "Outage Credit",
        "specialist": "network",
        "intents": ["connectivity", "speed", "credit_write"],
        "kb_scope": ["KB-OUTAGE", "KB-NOSIGNAL", "KB-SPEED", "KB-CREDIT"],
        "allowed_actions": ["apply_credit", "create_ticket"],
        "credit_cap": CREDIT_CAP,
        "escalation": "network_ops",
        "description": "Confirmed-outage conversations: status from "
                       "network state, proactive gated outage credit.",
    },
    "plan_change": {
        "name": "Plan Change",
        "specialist": "plan",
        "intents": ["plan_change", "usage", "qa"],
        "kb_scope": ["KB-PLANS", "KB-DATA", "KB-OVERAGE"],
        "allowed_actions": ["plan_change", "add_note"],
        "credit_cap": 0,
        "escalation": "retention_desk",
        "description": "Plan switches grounded in the plan catalogue "
                       "and the subscriber's real usage.",
    },
}

# intent -> specialist template id (the orchestrator's routing table)
ROUTES: dict[str, str] = {}
for _tid, _spec in TEMPLATES.items():
    for _intent in _spec["intents"]:
        ROUTES.setdefault(_intent, _tid)
# explicit wins where intents overlap
ROUTES["credit_write"] = "billing_dispute"
ROUTES["connectivity"] = "outage_credit"
ROUTES["speed"] = "outage_credit"
ROUTES["plan_change"] = "plan_change"

CONFIG_KEYS = {"credit_cap", "escalation", "kb_scope",
               "allowed_actions", "partner_name"}


class TemplateError(ValueError):
    """Raised when a template instantiation config is invalid."""


def list_templates() -> list[dict]:
    return [{"id": tid, "name": s["name"], "specialist": s["specialist"],
             "intents": list(s["intents"]),
             "description": s["description"]}
            for tid, s in sorted(TEMPLATES.items())]


def instantiate(template_id: str, config: dict | None = None) -> dict:
    """Create a validated partner instance of a template.

    Returns a plain dict (JSON-serialisable) the rest of the kit
    consumes. Raises TemplateError on any invalid override — a partner
    misconfiguration must fail loudly at deploy time, not at runtime.
    """
    if template_id not in TEMPLATES:
        raise TemplateError(f"unknown template {template_id!r}; "
                            f"known: {sorted(TEMPLATES)}")
    config = dict(config or {})
    unknown = set(config) - CONFIG_KEYS
    if unknown:
        raise TemplateError(f"unknown config keys: {sorted(unknown)}")
    spec = copy.deepcopy(TEMPLATES[template_id])
    spec.update(config)
    spec["id"] = template_id
    spec["partner_name"] = config.get("partner_name", "default-partner")

    cap = spec["credit_cap"]
    if not isinstance(cap, (int, float)) or cap < 0 or cap > CREDIT_CAP:
        raise TemplateError(
            f"credit_cap {cap!r} out of range 0..{CREDIT_CAP} — the kit "
            "never lets a template raise the care cap above policy")
    bad_kb = [a for a in spec["kb_scope"] if a not in kb_mod.BY_ID]
    if bad_kb:
        raise TemplateError(f"kb_scope names unknown articles: {bad_kb}")
    if not spec["kb_scope"]:
        raise TemplateError("kb_scope may not be empty — an ungrounded "
                            "template cannot be certified")
    from ..gate import ALLOWED_ACTIONS
    bad_actions = [a for a in spec["allowed_actions"]
                   if a not in ALLOWED_ACTIONS]
    if bad_actions:
        raise TemplateError(f"allowed_actions not on the care "
                            f"allowlist: {bad_actions}")
    if "apply_credit" in spec["allowed_actions"] and cap == 0:
        raise TemplateError("apply_credit allowed but credit_cap is 0")
    return spec


def route(message: str) -> dict:
    """Orchestrator routing decision for one subscriber message."""
    intent = classify(message)
    template_id = ROUTES.get(intent)
    return {"intent": intent, "template_id": template_id,
            "specialist": (TEMPLATES[template_id]["specialist"]
                           if template_id else None)}


class Orchestrator:
    """Router + specialist sub-agents over instantiated templates.

    One shared Gate for the whole conversation: whichever specialist
    proposes a write, the same approval policy decides it and the
    ledger guarantees exactly-once execution.
    """

    def __init__(self, instances: dict[str, dict] | None = None):
        self.instances = instances or {
            tid: instantiate(tid) for tid in TEMPLATES}
        self.gate = Gate()
        self.trace: list[dict] = []

    def handle(self, message: str, case_id: str, subscriber_id: str,
               identity_verified: bool = True,
               credit_amount: int | None = None,
               to_plan: str | None = None) -> dict:
        decision = route(message)
        entry = {"message": message, **decision}
        tid = decision["template_id"]
        if tid is None:
            entry["outcome"] = "no_specialist"
            self.trace.append(entry)
            return entry
        inst = self.instances[tid]
        action = None
        payload: dict = {}
        if decision["intent"] == "credit_write" and \
                "apply_credit" in inst["allowed_actions"]:
            action, payload = "apply_credit", {"amount": credit_amount or 0}
        elif decision["intent"] == "plan_change" and \
                "plan_change" in inst["allowed_actions"]:
            action, payload = "plan_change", {"to_plan": to_plan}
        if action is None:
            entry["outcome"] = "answered_by_specialist"
            self.trace.append(entry)
            return entry
        req = WriteRequest(case_id, subscriber_id, action, payload,
                           identity_verified)
        self.gate.submit(req)
        entry["outcome"] = ("write_executed" if req.status == "APPROVED"
                            else "write_denied")
        entry["write"] = {"action": action, "status": req.status,
                          "reason": req.decision_reason,
                          "receipt": (req.receipt or {}).get("receipt_id")}
        self.trace.append(entry)
        return entry
