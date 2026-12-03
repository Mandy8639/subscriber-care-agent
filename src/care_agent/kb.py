"""Synthetic telecom knowledge base + deterministic retrieval.

The carrier ("NorthPeak Wireless") and every article are fictional.
Retrieval is a transparent token-overlap ranker: keyword hits weigh
double, body hits single. Confidence is the top score normalised by
the query's own token count, so the agent can abstain when nothing in
the base actually covers the question.
"""

from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[a-z0-9$]+")

STOPWORDS = {
    "a", "an", "the", "is", "it", "i", "my", "me", "to", "of", "on",
    "in", "and", "or", "for", "this", "that", "have", "has", "do",
    "does", "did", "can", "could", "please", "just", "with", "from",
    "about", "what", "when", "why", "how", "much", "many", "am", "are",
    "was", "were", "be", "been", "you", "your", "we", "our", "if",
    "so", "but", "not", "no", "yes", "will", "would", "there", "here",
}


_SYNONYMS = {"gigs": "gb", "gig": "gb"}


def _stem(tok: str) -> str:
    if tok in _SYNONYMS:
        return _SYNONYMS[tok]
    if len(tok) > 4 and tok.endswith("ing"):
        tok = tok[:-3]
    elif len(tok) > 4 and tok.endswith("ed"):
        tok = tok[:-2]
    elif len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        tok = tok[:-1]
    return tok


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN_RE.findall(text.lower())
            if t not in STOPWORDS]


ARTICLES: list[dict] = [
    {
        "id": "KB-BILL-CYCLE",
        "title": "Billing cycle and due dates",
        "keywords": ["bill", "billing", "cycle", "due", "date", "invoice",
                     "statement", "late", "fee", "pay"],
        "body": ("Your billing cycle closes on the 15th of each month. "
                 "Payment is due 21 days after the cycle closes. A late "
                 "fee of $7 applies after a 5-day grace period."),
        "facts": {"cycle_close": "closes on the 15th", "due": "21 days",
                  "late_fee": "$7", "grace": "5-day grace period"},
    },
    {
        "id": "KB-OVERAGE",
        "title": "Data overage and throttling",
        "keywords": ["overage", "over", "data", "extra", "charge", "gb",
                     "exceed", "limit", "throttle", "slowed"],
        "body": ("On legacy metered plans, data over the plan allowance "
                 "is billed at $12 per GB. On Unlimited plans there is "
                 "no overage charge; after 50 GB in a cycle, speeds may "
                 "be throttled to 1.5 Mbps during congestion."),
        "facts": {"legacy_rate": "$12 per GB", "unlimited": "no overage charge",
                  "throttle": "1.5 Mbps", "throttle_at": "50 GB"},
    },
    {
        "id": "KB-PLANS",
        "title": "Plan catalog and plan changes",
        "keywords": ["plan", "plans", "start", "plus", "unlimited",
                     "premium", "price", "cost", "switch", "change",
                     "upgrade", "downgrade"],
        "body": ("Plans: Start 10 GB for $45/mo, Plus 30 GB for $60/mo, "
                 "Unlimited for $75/mo, Unlimited Premium for $90/mo "
                 "(100 GB of premium data). Plan changes take effect at "
                 "the next cycle unless an immediate change is requested, "
                 "which is prorated."),
        "facts": {"start": "$45", "plus": "$60", "unlimited": "$75",
                  "premium": "$90", "premium_data": "100 GB"},
    },
    {
        "id": "KB-OUTAGE",
        "title": "Outage handling and credits",
        "keywords": ["outage", "down", "service", "network", "area",
                     "internet", "connection", "dropped"],
        "body": ("When a network outage is confirmed in a subscriber's "
                 "area, the subscriber is told the area is affected and "
                 "that crews are working on it. Confirmed outages earn "
                 "an automatic credit of $5 per day of outage, up to "
                 "$25, applied within two billing cycles."),
        "facts": {"credit": "$5 per day", "credit_cap": "$25",
                  "applied": "two billing cycles"},
    },
    {
        "id": "KB-NOSIGNAL",
        "title": "No-signal troubleshooting",
        "keywords": ["signal", "bars", "reception", "calls", "dropping",
                     "restart", "sim", "airplane"],
        "body": ("For no-signal problems with no confirmed outage: "
                 "restart the phone, toggle airplane mode on and off, "
                 "reseat the SIM card, and check for a carrier settings "
                 "update. If signal does not return, the device or SIM "
                 "may need replacement."),
        "facts": {"step1": "restart the phone", "step2": "airplane mode",
                  "step3": "reseat the SIM"},
    },
    {
        "id": "KB-ROAMING",
        "title": "International roaming charges",
        "keywords": ["roaming", "travel", "international", "abroad",
                     "canada", "mexico", "country", "trip"],
        "body": ("With the travel pass, roaming costs $10 per day per "
                 "line on days the line is used abroad. Without a travel "
                 "pass, pay-per-use rates apply: data is $2.05 per MB, "
                 "which adds up quickly."),
        "facts": {"pass": "$10 per day", "paygo": "$2.05 per MB"},
    },
    {
        "id": "KB-AUTOPAY",
        "title": "Autopay and paperless discount",
        "keywords": ["autopay", "auto", "pay", "paperless", "discount",
                     "enroll", "save"],
        "body": ("Enrolling in autopay with paperless billing saves "
                 "$10 per line per month. The discount starts on the "
                 "next bill after enrollment."),
        "facts": {"discount": "$10 per line per month",
                  "starts": "next bill"},
    },
    {
        "id": "KB-LOYALTY",
        "title": "Loyalty credit and retention offers",
        "keywords": ["loyalty", "loyal", "tenure", "years", "retention",
                     "save", "offer", "leaving", "switching", "cancel"],
        "body": ("Subscribers with 24 months or more of tenure on an "
                 "Unlimited plan qualify for a $10/mo loyalty credit. "
                 "Subscribers showing churn risk may be offered a save "
                 "offer of $15/mo for 6 months."),
        "facts": {"tenure": "24 months", "loyalty_credit": "$10/mo",
                  "save_offer": "$15/mo for 6 months"},
    },
    {
        "id": "KB-CREDIT",
        "title": "Goodwill credit policy",
        "keywords": ["credit", "goodwill", "refund", "waive",
                     "compensation", "adjustment"],
        "body": ("Care agents may propose a goodwill credit of up to "
                 "$25 per incident. Credits above $25 cannot be approved "
                 "at the care level. Approved credits appear within two "
                 "billing cycles."),
        "facts": {"cap": "$25", "applied": "two billing cycles"},
    },
    {
        "id": "KB-DEVICE",
        "title": "Device damage and protection",
        "keywords": ["device", "phone", "cracked", "screen", "broken",
                     "damage", "warranty", "repair", "protection"],
        "body": ("Manufacturing defects are covered by warranty for 24 "
                 "months. Accidental damage such as a cracked screen is "
                 "covered only with the device protection plan "
                 "($13/mo), which includes same-day screen repair in "
                 "most areas."),
        "facts": {"warranty": "24 months", "protection": "$13/mo",
                  "repair": "same-day screen repair"},
    },
    {
        "id": "KB-SIM",
        "title": "SIM and eSIM swaps",
        "keywords": ["sim", "esim", "swap", "activate", "new", "phone",
                     "transfer", "number"],
        "body": ("Moving a line to a new phone or eSIM is a SIM swap. "
                 "Because SIM swaps are a common fraud vector, they "
                 "require verified account-holder identity and are "
                 "executed as a gated account write."),
        "facts": {"requires": "verified account-holder identity"},
    },
    {
        "id": "KB-PORT",
        "title": "Porting a number out",
        "keywords": ["port", "porting", "pin", "transfer", "leave",
                     "carrier", "number"],
        "body": ("To port a number to another carrier, the subscriber "
                 "needs the account number and a port-out PIN. The PIN "
                 "is generated as a gated account write after identity "
                 "verification and stays valid for 7 days."),
        "facts": {"valid": "7 days", "requires": "identity verification"},
    },
    {
        "id": "KB-DATA",
        "title": "Checking data usage",
        "keywords": ["usage", "used", "data", "left", "remaining",
                     "check", "gb"],
        "body": ("Current-cycle data usage is read from the billing "
                 "system. Usage alerts are sent at 75%, 90%, and 100% "
                 "of the plan allowance."),
        "facts": {"alerts": "75%, 90%, and 100%"},
    },
    {
        "id": "KB-SPEED",
        "title": "Slow data speeds",
        "keywords": ["slow", "speed", "speeds", "throttle", "throttled",
                     "premium", "congestion", "fast"],
        "body": ("Speeds slow when a subscriber passes their premium "
                 "data bucket (100 GB on Unlimited Premium) or during "
                 "heavy network congestion. After the premium bucket, "
                 "speeds are reduced until the next cycle."),
        "facts": {"premium_bucket": "100 GB", "effect": "speeds are reduced"},
    },
]

BY_ID = {a["id"]: a for a in ARTICLES}


def retrieve(query: str, top_k: int = 3) -> list[tuple[dict, float]]:
    """Return [(article, confidence)] ranked by weighted token overlap."""
    qtokens = tokenize(query)
    if not qtokens:
        return []
    qset = set(qtokens)
    scored = []
    for art in ARTICLES:
        kw = set(art["keywords"])
        body_tokens = set(tokenize(art["body"] + " " + art["title"]))
        score = 2.0 * len(qset & kw) + 1.0 * len(qset & body_tokens)
        if score > 0:
            scored.append((art, score / (2.0 * len(qset))))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_k]
