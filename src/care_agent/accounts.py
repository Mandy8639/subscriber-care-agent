"""Synthetic subscriber accounts and the tools the agent reads them with.

Every subscriber is fictional. Account state is the ground truth the
simulation scores against (plan type, usage, zone), so the agent's
answers are checkable against data, not vibes.
"""

from __future__ import annotations

import copy

SUBSCRIBERS: dict[str, dict] = {
    "SUB-1001": {"name": "Amara Osei", "plan": "Plus", "plan_gb": 30,
                 "tenure_months": 31, "autopay": True, "zone": "zone-3",
                 "device": "Phone 15", "protection": False,
                 "usage_gb": 12.3, "overage_last_bill": False},
    "SUB-1002": {"name": "Dan Whitaker", "plan": "Start", "plan_gb": 10,
                 "tenure_months": 8, "autopay": False, "zone": "zone-5",
                 "device": "Pixel 8", "protection": False,
                 "usage_gb": 8.4, "overage_last_bill": True},
    "SUB-1003": {"name": "Priya Nair", "plan": "Unlimited", "plan_gb": None,
                 "tenure_months": 40, "autopay": True, "zone": "zone-7",
                 "device": "Phone 14", "protection": True,
                 "usage_gb": 61.0, "overage_last_bill": False},
    "SUB-1004": {"name": "Marcus Lee", "plan": "Unlimited Premium",
                 "plan_gb": 100, "tenure_months": 14, "autopay": True,
                 "zone": "zone-7", "device": "Galaxy S24",
                 "protection": False, "usage_gb": 104.0,
                 "overage_last_bill": False},
    "SUB-1005": {"name": "Sofia Reyes", "plan": "Plus", "plan_gb": 30,
                 "tenure_months": 5, "autopay": False, "zone": "zone-2",
                 "device": "Phone 13", "protection": True,
                 "usage_gb": 9.1, "overage_last_bill": False},
    "SUB-1006": {"name": "Tom Becker", "plan": "Start", "plan_gb": 10,
                 "tenure_months": 19, "autopay": False, "zone": "zone-4",
                 "device": "Pixel 7", "protection": False,
                 "usage_gb": 4.2, "overage_last_bill": False},
    "SUB-1007": {"name": "Grace Liu", "plan": "Unlimited", "plan_gb": None,
                 "tenure_months": 27, "autopay": True, "zone": "zone-3",
                 "device": "Phone 15 Pro", "protection": True,
                 "usage_gb": 33.5, "overage_last_bill": False},
    "SUB-1008": {"name": "Omar Haddad", "plan": "Plus", "plan_gb": 30,
                 "tenure_months": 11, "autopay": False, "zone": "zone-6",
                 "device": "Galaxy S23", "protection": False,
                 "usage_gb": 31.8, "overage_last_bill": True},
    "SUB-1009": {"name": "June Park", "plan": "Unlimited Premium",
                 "plan_gb": 100, "tenure_months": 52, "autopay": True,
                 "zone": "zone-1", "device": "Phone 16",
                 "protection": True, "usage_gb": 47.0,
                 "overage_last_bill": False},
    "SUB-1010": {"name": "Eli Novak", "plan": "Plus", "plan_gb": 30,
                 "tenure_months": 3, "autopay": False, "zone": "zone-8",
                 "device": "Pixel 9", "protection": False,
                 "usage_gb": 2.0, "overage_last_bill": False},
}

LEGACY_PLANS = {"Start", "Plus"}  # metered plans that bill overage


def get_account(subscriber_id: str) -> dict:
    return copy.deepcopy(SUBSCRIBERS[subscriber_id])


def get_billing(subscriber_id: str) -> dict:
    a = SUBSCRIBERS[subscriber_id]
    return {"usage_gb": a["usage_gb"], "plan_gb": a["plan_gb"],
            "overage_last_bill": a["overage_last_bill"],
            "autopay": a["autopay"]}


def get_network_status(zone: str, network_state: dict) -> dict:
    """network_state is the scenario's hidden ground truth."""
    outage_zones = network_state.get("outage_zones", [])
    return {"zone": zone, "outage": zone in outage_zones}
