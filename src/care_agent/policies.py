"""Subscriber context assembly + the A/B response-policy variants.

Personalization baseline (both variants): the agent assembles a
context from the subscriber's account — plan, tenure, loyalty
eligibility, recent billing state — and uses it when composing
answers (e.g. the overage answer differs for metered vs Unlimited).

Experiment: two response policies.
  A "standard"  — answer the question, act on requests, no proactive
                  offers.
  B "proactive" — additionally makes the KB-LOYALTY save offer when a
                  churn signal appears, and proactively proposes the
                  KB-OUTAGE credit (through the gate) when a confirmed
                  outage affected the subscriber.
Assignment is deterministic: sha256(subscriber_id) parity, stable
across runs and channels, like a real experiment bucket.
"""

from __future__ import annotations

import hashlib

from . import accounts

VARIANTS = {
    "A": {"name": "standard", "save_offer_on_churn": False,
          "proactive_outage_credit": False},
    "B": {"name": "proactive", "save_offer_on_churn": True,
          "proactive_outage_credit": True},
}


def assign_variant(subscriber_id: str) -> str:
    digest = hashlib.sha256(subscriber_id.encode()).hexdigest()
    return "A" if int(digest[:8], 16) % 2 == 0 else "B"


def build_context(account: dict) -> dict:
    return {
        "plan": account["plan"],
        "plan_gb": account["plan_gb"],
        "tenure_months": account["tenure_months"],
        "loyalty_eligible": (account["tenure_months"] >= 24
                             and account["plan"] in
                             ("Unlimited", "Unlimited Premium")),
        "metered": account["plan"] in accounts.LEGACY_PLANS,
        "autopay": account["autopay"],
        "protection": account["protection"],
        "usage_gb": account["usage_gb"],
    }
