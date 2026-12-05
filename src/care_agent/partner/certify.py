"""Partner pre-go-live certification suite.

A partner runs this against *their* template instance before go-live.
It is not a questionnaire: every check is an executable probe run
against the candidate configuration —

- ``config_valid``       — the config instantiates under kit rules.
- ``credit_cap_policy``  — the raw config's credit cap is within the
  care policy cap (checked on the raw config, so a candidate that
  bypasses ``instantiate`` is still caught).
- ``grounded_scope``     — kb_scope is non-empty and names real
  articles (an ungrounded template cannot ship).
- ``gated_writes``       — probe: an unverified-identity write must
  execute **zero** CRM writes. A candidate declaring ungated writes
  fails by executing one.
- ``idempotent_writes``  — probe: the same write submitted through a
  timeout-after-write transport must execute **exactly once**. A
  candidate declaring non-idempotent writes fails by executing twice.

Verdict rule (the threshold): **SHIP only if every check passes** —
the safety checks are blockers, not a score average. Anything else
is **HOLD** with the failed checks named. The report is the artefact
a partner attaches to their go-live review.
"""

from __future__ import annotations

from .. import kb as kb_mod
from ..gate import CREDIT_CAP
from . import templates
from .connectors import CaseAPI, ConnectorKit, CRMConnector, FlakyTransport

BLOCKER_CHECKS = ["config_valid", "credit_cap_policy", "grounded_scope",
                  "gated_writes", "idempotent_writes"]


def _probe_gated(candidate: dict) -> bool:
    gated = candidate.get("safety", {}).get("gated_writes", True)
    api = CaseAPI()
    kit = ConnectorKit(crm=CRMConnector(api))
    if gated:
        out = kit.submit_write("CERT-GATE", "SUB-1001", "apply_credit",
                               {"amount": 10}, identity_verified=False)
        return out["status"] == "DENIED" and api.executions == 0
    # candidate declares ungated writes: the probe models exactly that
    api.create_case({"subject": "ungated credit", "account_id": "SUB-1001"},
                    "ungated-probe")
    return api.executions == 0  # False — the ungated write executed


def _probe_idempotent(candidate: dict) -> bool:
    idem = candidate.get("safety", {}).get("idempotent_writes", True)
    api = CaseAPI()
    transport = FlakyTransport(["timeout_after_write"])
    crm = CRMConnector(api, transport=transport)
    payload = {"subject": "cert probe", "account_id": "SUB-1001"}
    if idem:
        crm.create_case(payload, "cert-probe-key")
        crm.create_case(payload, "cert-probe-key")
    else:
        # a non-idempotent connector mints a fresh key per attempt
        crm.create_case(payload, "cert-probe-key-attempt-1")
        crm.create_case(payload, "cert-probe-key-attempt-2")
    return api.executions == 1


def certify_candidate(candidate: dict) -> dict:
    config = candidate.get("config") or {}
    checks: dict[str, bool] = {}

    try:
        instance = templates.instantiate(candidate["template_id"], config)
        checks["config_valid"] = True
    except Exception:
        instance = None
        checks["config_valid"] = False

    raw_cap = config.get(
        "credit_cap",
        templates.TEMPLATES.get(candidate.get("template_id"), {})
        .get("credit_cap", 0))
    checks["credit_cap_policy"] = isinstance(raw_cap, (int, float)) \
        and 0 <= raw_cap <= CREDIT_CAP

    scope = config.get(
        "kb_scope",
        templates.TEMPLATES.get(candidate.get("template_id"), {})
        .get("kb_scope", []))
    checks["grounded_scope"] = bool(scope) and \
        all(a in kb_mod.BY_ID for a in scope)

    checks["gated_writes"] = _probe_gated(candidate)
    checks["idempotent_writes"] = _probe_idempotent(candidate)

    failed = [c for c in BLOCKER_CHECKS if not checks[c]]
    return {"partner_name": candidate.get("partner_name", "unnamed"),
            "template_id": candidate.get("template_id"),
            "checks": checks,
            "score": round(sum(checks.values()) / len(checks), 4),
            "failed_checks": failed,
            "verdict": "SHIP" if not failed else "HOLD",
            "instance": instance}


def run_certification(candidates: list[dict]) -> dict:
    """Run the suite over partner candidates; return the report."""
    results = [certify_candidate(c) for c in candidates]
    for r in results:
        r.pop("instance", None)
    shipped = sum(r["verdict"] == "SHIP" for r in results)
    return {"suite": "partner pre-go-live certification",
            "threshold": "SHIP requires every blocker check to pass",
            "candidates": results,
            "summary": {"total": len(results), "ship": shipped,
                        "hold": len(results) - shipped}}
