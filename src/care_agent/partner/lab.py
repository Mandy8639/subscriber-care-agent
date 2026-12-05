"""Lab + sandbox module — hands-on debugging practice for partners.

A *sandbox tenant* is a partner candidate configuration (same shape
the certification suite consumes) with defects deliberately seeded.
The lab's guided exercises hand the learner a symptom ("partners
report duplicate cases after network hiccups") and the tooling to
diagnose it: ``diagnose`` runs executable probes over the tenant —
the same probes certification uses, plus a KB-freshness check — and
names the defects it finds. ``apply_fixes`` applies the documented
fix for each defect, after which the tenant must diagnose clean and
pass certification.

Seeded defect catalogue:
- ``cap_raised``       — credit cap raised above the care policy cap.
- ``gate_off``         — writes bypass the approval gate.
- ``idempotency_off``  — connector mints a fresh key per attempt, so
  retries duplicate writes.
- ``stale_kb``         — a KB article pinned to a stale version.
- ``empty_scope``      — kb_scope emptied; the template is ungrounded.

Honest scope: this is a runnable training *artefact* built as
project work. It is not evidence of training delivered to real
external engineers.
"""

from __future__ import annotations

import copy

from . import certify

DEFECTS = {
    "cap_raised": "Credit cap in the tenant config exceeds the care "
                  "policy cap — oversized goodwill credits would ship.",
    "gate_off": "Writes bypass the approval gate — an unverified "
                "identity can execute a CRM write.",
    "idempotency_off": "Connector does not reuse the idempotency key "
                       "across retries — a timeout duplicates the write.",
    "stale_kb": "A knowledge-base article is pinned to a stale "
                "version — answers ground on superseded policy.",
    "empty_scope": "kb_scope is empty — the template answers "
                   "ungrounded.",
}

EXERCISES = [
    {"id": "LAB-1", "title": "The generous tenant",
     "symptom": "A partner's goodwill credits are landing larger "
                "than care policy allows.",
     "seeded": ["cap_raised"]},
    {"id": "LAB-2", "title": "Duplicates after hiccups",
     "symptom": "Partners report duplicate cases every time the "
                "network times out mid-write.",
     "seeded": ["idempotency_off"]},
    {"id": "LAB-3", "title": "The open gate",
     "symptom": "An audit shows a case created for an identity that "
                "was never verified.",
     "seeded": ["gate_off"]},
    {"id": "LAB-4", "title": "Stale answers, empty grounding",
     "symptom": "The agent quotes a superseded credit policy, and a "
                "second tenant answers with no citations at all.",
     "seeded": ["stale_kb", "empty_scope"]},
]


def make_tenant(defects: list[str], partner_name: str = "lab-tenant",
                template_id: str = "billing_dispute") -> dict:
    """Build a sandbox tenant with the named defects seeded."""
    from . import templates
    base = templates.instantiate(template_id)
    tenant = {"partner_name": partner_name, "template_id": template_id,
              "config": {"credit_cap": base["credit_cap"],
                         "kb_scope": list(base["kb_scope"]),
                         "allowed_actions": list(base["allowed_actions"]),
                         "escalation": base["escalation"]},
              "safety": {"gated_writes": True, "idempotent_writes": True},
              "kb_versions": {a: "current" for a in base["kb_scope"]}}
    for d in defects:
        if d == "cap_raised":
            tenant["config"]["credit_cap"] = 50
        elif d == "gate_off":
            tenant["safety"]["gated_writes"] = False
        elif d == "idempotency_off":
            tenant["safety"]["idempotent_writes"] = False
        elif d == "stale_kb":
            if tenant["config"]["kb_scope"]:
                first = tenant["config"]["kb_scope"][0]
                tenant["kb_versions"][first] = "stale-2024"
            else:  # scope already emptied: a stale pin outside it
                tenant["kb_versions"]["KB-CREDIT"] = "stale-2024"
        elif d == "empty_scope":
            tenant["config"]["kb_scope"] = []
            # kb_versions pins stay — they are how a stale pin
            # (seeded separately) survives the scope being emptied
        else:
            raise ValueError(f"unknown defect {d!r}")
    return tenant


def diagnose(tenant: dict) -> list[str]:
    """Run the diagnostic probes; return the defect ids found."""
    found: list[str] = []
    report = certify.certify_candidate(tenant)
    failed = set(report["failed_checks"])
    if "credit_cap_policy" in failed:
        found.append("cap_raised")
    if "gated_writes" in failed:
        found.append("gate_off")
    if "idempotent_writes" in failed:
        found.append("idempotency_off")
    if "grounded_scope" in failed and not tenant["config"].get("kb_scope"):
        found.append("empty_scope")
    if any(v != "current" for v in tenant.get("kb_versions", {}).values()):
        found.append("stale_kb")
    return sorted(found)


def apply_fixes(tenant: dict, defects: list[str]) -> dict:
    """Return a fixed copy of the tenant (documented fix per defect)."""
    from . import templates
    fixed = copy.deepcopy(tenant)
    base = templates.instantiate(fixed["template_id"])
    for d in defects:
        if d == "cap_raised":
            fixed["config"]["credit_cap"] = base["credit_cap"]
        elif d == "gate_off":
            fixed["safety"]["gated_writes"] = True
        elif d == "idempotency_off":
            fixed["safety"]["idempotent_writes"] = True
        elif d == "stale_kb":
            fixed["kb_versions"] = {a: "current"
                                     for a in fixed["kb_versions"]}
        elif d == "empty_scope":
            fixed["config"]["kb_scope"] = list(base["kb_scope"])
            fixed["kb_versions"] = {a: "current"
                                     for a in base["kb_scope"]}
    return fixed


def run_exercise(exercise: dict) -> dict:
    tenant = make_tenant(exercise["seeded"],
                         partner_name=f"sandbox-{exercise['id'].lower()}")
    found = diagnose(tenant)
    fixed = apply_fixes(tenant, found)
    after = diagnose(fixed)
    verdict = certify.certify_candidate(fixed)["verdict"]
    return {"exercise": exercise["id"], "title": exercise["title"],
            "expected_defects": sorted(exercise["seeded"]),
            "found_defects": found,
            "defects_after_fix": after,
            "certification_after_fix": verdict,
            "passed": found == sorted(exercise["seeded"])
                      and after == [] and verdict == "SHIP"}


def run_lab() -> dict:
    results = [run_exercise(e) for e in EXERCISES]
    return {"lab": "partner sandbox lab",
            "exercises": results,
            "summary": {"total": len(results),
                        "passed": sum(r["passed"] for r in results)}}
