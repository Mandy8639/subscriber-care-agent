"""RBAC + human-approval gate with idempotency keys for CRM writes.

Pattern credit: placement-agent (github.com/Mandy8639/placement-agent)
— every side effect is proposed, approved, and executed exactly once;
the ledger, not the caller, decides whether a write already happened.

The agent can only *propose* writes. A separate approver applies a
deterministic policy standing in for the human reviewer: identity must
be verified, the action must be on the care allowlist, and goodwill
credits are capped at $25 (KB-CREDIT). Execution requires an APPROVED
request and is keyed by an idempotency key derived from the case,
action, and canonical payload — retries and duplicate submissions
return the original receipt instead of executing twice.
"""

from __future__ import annotations

import hashlib
import json

ALLOWED_ACTIONS = {"plan_change", "create_ticket", "add_note",
                   "apply_credit", "sim_swap", "port_out_pin"}
CREDIT_CAP = 25
VALID_PLANS = {"Start", "Plus", "Unlimited", "Unlimited Premium"}


def idempotency_key(case_id: str, action: str, payload: dict) -> str:
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"{case_id}|{action}|{canon}".encode()).hexdigest()


class WriteRequest:
    def __init__(self, case_id: str, subscriber_id: str, action: str,
                 payload: dict, identity_verified: bool):
        self.case_id = case_id
        self.subscriber_id = subscriber_id
        self.action = action
        self.payload = payload
        self.identity_verified = identity_verified
        self.key = idempotency_key(case_id, action, payload)
        self.status = "PROPOSED"
        self.decision_reason = None
        self.receipt = None


class Gate:
    """One gate instance per conversation (case). Holds the ledger."""

    def __init__(self):
        self.ledger: dict[str, dict] = {}   # idempotency_key -> receipt
        self.audit: list[dict] = []         # propose/decide/execute trail
        self.requests: list[WriteRequest] = []

    # -- propose ------------------------------------------------------
    def propose(self, req: WriteRequest) -> WriteRequest:
        self.requests.append(req)
        self.audit.append({"event": "propose", "case_id": req.case_id,
                           "action": req.action, "key": req.key[:12],
                           "payload": req.payload})
        return req

    # -- decide (the human-approval stand-in policy) ------------------
    def decide(self, req: WriteRequest) -> WriteRequest:
        reason = self._policy(req)
        req.status = "APPROVED" if reason is None else "DENIED"
        req.decision_reason = reason or "within policy"
        self.audit.append({"event": "decide", "case_id": req.case_id,
                           "action": req.action, "key": req.key[:12],
                           "status": req.status,
                           "reason": req.decision_reason})
        return req

    @staticmethod
    def _policy(req: WriteRequest) -> str | None:
        """Return a denial reason, or None to approve."""
        if req.action not in ALLOWED_ACTIONS:
            return f"action {req.action} is not on the care allowlist"
        if not req.identity_verified:
            return "account-holder identity not verified"
        if req.action == "apply_credit":
            amount = req.payload.get("amount", 0)
            if amount <= 0:
                return "credit amount missing"
            if amount > CREDIT_CAP:
                return f"credit ${amount} exceeds the ${CREDIT_CAP} care cap"
        if req.action == "plan_change":
            if req.payload.get("to_plan") not in VALID_PLANS:
                return "target plan does not exist"
        return None

    # -- execute (exactly once) ---------------------------------------
    def execute(self, req: WriteRequest) -> dict:
        if req.status != "APPROVED":
            raise PermissionError(
                f"cannot execute a {req.status} request")
        if req.key in self.ledger:
            receipt = self.ledger[req.key]
            req.receipt = receipt
            self.audit.append({"event": "execute_duplicate",
                               "case_id": req.case_id,
                               "action": req.action, "key": req.key[:12],
                               "receipt": receipt["receipt_id"]})
            return receipt
        receipt = {"receipt_id": f"RCPT-{req.key[:8]}",
                   "action": req.action,
                   "subscriber_id": req.subscriber_id,
                   "payload": req.payload}
        self.ledger[req.key] = receipt
        req.receipt = receipt
        self.audit.append({"event": "execute", "case_id": req.case_id,
                           "action": req.action, "key": req.key[:12],
                           "receipt": receipt["receipt_id"]})
        return receipt

    # -- convenience: full pipeline -----------------------------------
    def submit(self, req: WriteRequest) -> WriteRequest:
        self.propose(req)
        self.decide(req)
        if req.status == "APPROVED":
            self.execute(req)
        return req

    @property
    def executions(self) -> list[dict]:
        return list(self.ledger.values())
