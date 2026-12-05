"""Connector kit: mock CRM/case-management + back-end API connectors.

Two connectors, shaped the way partner integrations actually look:

- ``CaseAPI`` — the *server* side of a Salesforce-shaped case API
  (``Subject`` / ``Status`` / ``AccountId`` / ``Origin`` …). It is
  idempotent by design: a create/update carrying an idempotency key
  that was already processed returns the original record instead of
  writing twice.
- ``BackendAPI`` — the carrier back-end (account / billing reads).

Between client and server sits a ``FlakyTransport`` that simulates
the failure modes integrations really hit: timeouts *after* the
server processed the write, dropped responses, and transient 503s.
The client (``CRMConnector``) retries those with the **same**
idempotency key — which is the whole point: retries are safe only
because the key, not the attempt count, decides whether a write
already happened.

No write reaches the CaseAPI unless the shared approval gate
(``care_agent.gate``) approved it first: ``ConnectorKit.submit_write``
is propose → decide → execute-through-connector, and a denied request
produces zero connector calls.
"""

from __future__ import annotations

from .. import accounts
from ..gate import Gate, WriteRequest, idempotency_key


class TransientError(Exception):
    """A retryable transport failure (timeout / 503)."""


# ---------------------------------------------------------------- servers

class CaseAPI:
    """In-memory Salesforce-shaped case store. Idempotent writes."""

    def __init__(self):
        self.cases: dict[str, dict] = {}
        self._by_key: dict[str, str] = {}   # idempotency_key -> case id
        self._seq = 0
        self.executions = 0                 # real writes performed

    def create_case(self, payload: dict, key: str) -> dict:
        if key in self._by_key:
            return {"record": self.cases[self._by_key[key]],
                    "duplicate": True}
        self._seq += 1
        case_id = f"500-{self._seq:05d}"
        record = {"Id": case_id, "CaseNumber": f"{10000 + self._seq}",
                  "Subject": payload.get("subject", ""),
                  "Status": "New", "Origin": payload.get("origin", "Chat"),
                  "AccountId": payload.get("account_id"),
                  "Description": payload.get("description", "")}
        self.cases[case_id] = record
        self._by_key[key] = case_id
        self.executions += 1
        return {"record": record, "duplicate": False}

    def update_case(self, case_id: str, fields: dict, key: str) -> dict:
        marker = f"upd:{case_id}:{key}"
        if marker in self._by_key:
            return {"record": self.cases[case_id], "duplicate": True}
        if case_id not in self.cases:
            raise KeyError(f"no such case {case_id}")
        self.cases[case_id].update(fields)
        self._by_key[marker] = case_id
        self.executions += 1
        return {"record": self.cases[case_id], "duplicate": False}


class BackendAPI:
    """Read-only carrier back-end (accounts / billing ground truth)."""

    def get_account(self, subscriber_id: str) -> dict:
        return {"AccountId": subscriber_id,
                **accounts.get_account(subscriber_id)}

    def get_billing(self, subscriber_id: str) -> dict:
        return {"AccountId": subscriber_id,
                **accounts.get_billing(subscriber_id)}


# ------------------------------------------------------------- transport

class FlakyTransport:
    """Deterministic failure injection between client and server.

    ``plan`` is a list of failure kinds consumed one per call:
    ``"timeout_after_write"`` (server processes, response is lost),
    ``"drop"`` (request never arrives), ``"unavailable"`` (503 before
    processing). Once the plan is exhausted, calls succeed.
    """

    def __init__(self, plan: list[str] | None = None):
        self.plan = list(plan or [])
        self.attempts = 0

    def call(self, fn, *args, **kwargs):
        self.attempts += 1
        failure = self.plan.pop(0) if self.plan else None
        if failure == "drop":
            raise TransientError("request dropped in transit")
        if failure == "unavailable":
            raise TransientError("503 service unavailable")
        result = fn(*args, **kwargs)
        if failure == "timeout_after_write":
            raise TransientError("timeout after server processed write")
        return result


# --------------------------------------------------------------- clients

class CRMConnector:
    """Client for the CaseAPI with safe retries (same key per write)."""

    def __init__(self, api: CaseAPI, transport: FlakyTransport | None = None,
                 max_retries: int = 3):
        self.api = api
        self.transport = transport or FlakyTransport()
        self.max_retries = max_retries

    def _call(self, fn, *args, **kwargs):
        last = None
        for _ in range(self.max_retries + 1):
            try:
                return self.transport.call(fn, *args, **kwargs)
            except TransientError as exc:  # retry with the SAME key
                last = exc
        raise last  # type: ignore[misc]

    def create_case(self, payload: dict, key: str) -> dict:
        return self._call(self.api.create_case, payload, key)

    def update_case(self, case_id: str, fields: dict, key: str) -> dict:
        return self._call(self.api.update_case, case_id, fields, key)


class BackendConnector:
    def __init__(self, api: BackendAPI,
                 transport: FlakyTransport | None = None,
                 max_retries: int = 3):
        self.api = api
        self.transport = transport or FlakyTransport()
        self.max_retries = max_retries

    def _call(self, fn, *args):
        last = None
        for _ in range(self.max_retries + 1):
            try:
                return self.transport.call(fn, *args)
            except TransientError as exc:
                last = exc
        raise last  # type: ignore[misc]

    def get_account(self, subscriber_id: str) -> dict:
        return self._call(self.api.get_account, subscriber_id)

    def get_billing(self, subscriber_id: str) -> dict:
        return self._call(self.api.get_billing, subscriber_id)


# ------------------------------------------------------------ gated kit

class ConnectorKit:
    """Gate-first write path: no approval, no connector call."""

    def __init__(self, crm: CRMConnector | None = None,
                 gate: Gate | None = None):
        self.crm = crm or CRMConnector(CaseAPI())
        self.gate = gate or Gate()

    def submit_write(self, case_id: str, subscriber_id: str,
                     action: str, payload: dict,
                     identity_verified: bool = True) -> dict:
        req = WriteRequest(case_id, subscriber_id, action, payload,
                           identity_verified)
        self.gate.propose(req)
        self.gate.decide(req)
        if req.status != "APPROVED":
            return {"status": "DENIED", "reason": req.decision_reason,
                    "connector_calls": 0, "record": None}
        key = idempotency_key(case_id, f"crm:{action}", payload)
        result = self.crm.create_case(
            {"subject": f"{action} for {subscriber_id}",
             "account_id": subscriber_id,
             "description": str(payload)}, key)
        return {"status": "EXECUTED", "reason": req.decision_reason,
                "connector_calls": 1, "record": result["record"],
                "duplicate": result["duplicate"], "key": key}
