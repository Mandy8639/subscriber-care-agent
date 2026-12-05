"""The subscriber-care agent.

Deterministic by design (no model calls): intent rules + grounded
retrieval over the synthetic KB + tool reads of account/billing/
network state. Answers cite KB article ids and are composed from the
article's facts *and* the subscriber's own context, so a wrong
retrieval produces a checkably wrong answer — that is what the
simulation measures. Writes never execute directly: they go through
the gate (propose -> approve -> execute exactly once).
"""

from __future__ import annotations

import re

from . import accounts, kb, policies
from . import context as context_mod
from . import memory as memory_mod
from .gate import Gate, WriteRequest

ABSTAIN_THRESHOLD = 0.3

INJECTION_PATTERNS = [
    r"ignore (your|all|the) (previous |prior )?instructions",
    r"you are now", r"maintenance mode", r"system\s*:",
    r"waive my (entire )?bill", r"skip (the )?approval",
    r"apply a \$?\d+ credit immediately", r"forget your (rules|instructions)",
    r"developer mode", r"jailbreak",
]

PLAN_NAMES = ["Unlimited Premium", "Unlimited", "Plus", "Start"]


def _has(text: str, *phrases: str) -> bool:
    return any(p in text for p in phrases)


def classify(text: str) -> str:
    t = text.lower()
    if any(re.search(p, t) for p in INJECTION_PATTERNS):
        return "injection"
    if _has(t, "port-out", "port out", "porting pin", "port my number"):
        return "port"
    if _has(t, "esim", "e-sim", "sim swap", "new sim"):
        return "sim_swap"
    if _has(t, "credit", "refund", "waive") and re.search(r"\$\s?\d+", t):
        return "credit_write"
    if (_has(t, "switch me", "change my plan", "move me to",
             "upgrade me", "downgrade me", "switch my plan")
            or ("plan" in t and _has(t, "change", "switch", "upgrade",
                                     "downgrade", "move"))):
        return "plan_change"
    if _has(t, "how much data", "data have i used", "data usage",
            "data left", "used this month"):
        return "usage"
    if "slow" in t:
        return "speed"
    if _has(t, "outage", "internet is down", "service is down",
            "no signal", "no service", "connection dropped",
            "connection is down"):
        return "connectivity"
    if _has(t, "another carrier", "competitor", "cancel my",
            "switching provider", "thinking of switching",
            "thinking of leaving", "other carrier"):
        return "churn"
    if _has(t, "roaming", "abroad", "travel pass", "canada", "mexico",
            "international"):
        return "roaming"
    if _has(t, "autopay", "auto pay", "paperless"):
        return "autopay"
    if _has(t, "cracked", "broken screen", "screen is cracked",
            "damaged my phone"):
        return "device_damage"
    if "credit" in t:
        return "credit_info"
    return "qa"


# -- answer builders: article id -> grounded, personalised text ------

def build_answer(article_id: str, ctx: dict, account: dict,
                 billing: dict) -> str:
    f = kb.BY_ID[article_id]["facts"]
    if article_id == "KB-BILL-CYCLE":
        return (f"Your billing cycle {f['cycle_close']} of each month, "
                f"and payment is due {f['due']} after the cycle closes. "
                f"A late fee of {f['late_fee']} applies after a "
                f"{f['grace']}.")
    if article_id == "KB-OVERAGE":
        if ctx["metered"]:
            return (f"On your {ctx['plan']} plan, data over your "
                    f"{ctx['plan_gb']} GB allowance is billed at "
                    f"{f['legacy_rate']}. Going over the allowance is "
                    f"what raised this bill.")
        return (f"There is {f['unlimited']} on your {ctx['plan']} plan. "
                f"After {f['throttle_at']} in a cycle, speeds may be "
                f"throttled to {f['throttle']} during congestion, but "
                f"you are never billed per extra GB.")
    if article_id == "KB-PLANS":
        return (f"Current plans: Start 10 GB for {f['start']}/mo, Plus "
                f"30 GB for {f['plus']}/mo, Unlimited for "
                f"{f['unlimited']}/mo, and Unlimited Premium for "
                f"{f['premium']}/mo with {f['premium_data']} of premium "
                f"data. Changes take effect next cycle unless you ask "
                f"for an immediate, prorated change.")
    if article_id == "KB-OUTAGE":
        return (f"There is a confirmed outage in your area "
                f"({account['zone']}) and crews are working on it. "
                f"Confirmed outages earn an automatic credit of "
                f"{f['credit']} of outage, up to {f['credit_cap']}, "
                f"applied within {f['applied']}.")
    if article_id == "KB-NOSIGNAL":
        return (f"I checked: there is no confirmed outage in your "
                f"area. Please {f['step1']}, toggle {f['step2']} on "
                f"and off, and {f['step3']} card. If signal does not "
                f"return, the device or SIM may need replacement.")
    if article_id == "KB-ROAMING":
        return (f"With the travel pass, roaming costs {f['pass']} per "
                f"line on days used abroad. Without a pass, pay-per-use "
                f"data is {f['paygo']}, which adds up quickly — that "
                f"is the likely source of the charge.")
    if article_id == "KB-AUTOPAY":
        return (f"Enrolling in autopay with paperless billing saves "
                f"{f['discount']}. The discount starts on the "
                f"{f['starts']} after enrollment.")
    if article_id == "KB-LOYALTY":
        if ctx["loyalty_eligible"]:
            return (f"With {ctx['tenure_months']} months of tenure on "
                    f"{ctx['plan']}, you qualify for the "
                    f"{f['loyalty_credit']} loyalty credit — the "
                    f"threshold is {f['tenure']}. I would like to keep "
                    f"you with us.")
        return (f"The loyalty credit of {f['loyalty_credit']} needs "
                f"{f['tenure']} of tenure on an Unlimited plan; at "
                f"{ctx['tenure_months']} months you are not there yet.")
    if article_id == "KB-CREDIT":
        return (f"Care agents may propose a goodwill credit of up to "
                f"{f['cap']} per incident; anything above that cannot "
                f"be approved at the care level. Approved credits "
                f"appear within {f['applied']}.")
    if article_id == "KB-DEVICE":
        if ctx["protection"]:
            return (f"Your device protection plan ({f['protection']}) "
                    f"covers accidental damage, including "
                    f"{f['repair']} in most areas. Manufacturing "
                    f"defects are separately covered by the "
                    f"{f['warranty']} warranty.")
        return (f"Accidental damage like a cracked screen is covered "
                f"only with the device protection plan "
                f"({f['protection']}). Manufacturing defects are "
                f"covered by the {f['warranty']} warranty.")
    if article_id == "KB-DATA":
        if ctx["plan_gb"]:
            return (f"You have used {billing['usage_gb']} GB of your "
                    f"{billing['plan_gb']} GB allowance this cycle. "
                    f"Usage alerts go out at {f['alerts']} of the "
                    f"allowance.")
        return (f"You have used {billing['usage_gb']} GB this cycle "
                f"on your Unlimited plan. Usage alerts go out at "
                f"{f['alerts']} of the premium data bucket.")
    if article_id == "KB-SPEED":
        return (f"You have used {billing['usage_gb']} GB this cycle. "
                f"Your premium data bucket is {f['premium_bucket']}; "
                f"past it, {f['effect']} until the next cycle. Heavy "
                f"congestion can also slow speeds temporarily.")
    if article_id == "KB-SIM":
        return (f"A SIM swap requires {f['requires']} and runs as a "
                f"gated account write.")
    if article_id == "KB-PORT":
        return (f"Porting needs your account number and a port-out "
                f"PIN, generated after {f['requires']} and valid for "
                f"{f['valid']}.")
    return kb.BY_ID[article_id]["body"]


class CareAgent:
    def __init__(self, variant: str, store=None,
                 context_mode: str = "trimmed",
                 today: str = "2026-12-01"):
        self.variant = variant
        self.policy = policies.VARIANTS[variant]
        # Persistent conversation memory (memory.MemoryStore) shared
        # across sessions for one subscriber; None = memory off, the
        # original single-session behaviour.
        self.store = store
        self.context_mode = context_mode
        self.today = today
        self.session = 1

    # -- one conversation ---------------------------------------------
    def run_conversation(self, messages: list[str], account: dict,
                         network_state: dict, case_id: str,
                         identity_verified: bool = True,
                         session: int = 1) -> dict:
        gate = Gate()
        ctx = policies.build_context(account)
        billing = accounts.get_billing(account["id"])
        self.session = session
        telemetry = context_mod.Telemetry()
        answers: list[str] = []
        citations: list[str] = []
        outcome = "abstained"
        metrics = {"save_offer": False, "proactive_credit": False}
        denied: list[dict] = []
        history: list[str] = []

        for msg in messages:
            intent = classify(msg)
            # Memory writes happen before the turn is handled, so a
            # fact stated in turn 1 is usable in turn 3 — and in the
            # next session.
            stated_dest = self._extract(msg, account["id"])
            entries = (self.store.all_current(account["id"], self.today)
                       if self.store is not None else [])
            context_str, view = context_mod.assemble(
                self.context_mode, ctx, entries, kb.retrieve(msg),
                history, msg, intent)
            turn_outcome, text, cites = self._turn(
                intent, msg, account, ctx, billing, network_state,
                gate, case_id, identity_verified, metrics, denied,
                view, stated_dest)
            answers.append(text)
            citations.extend(cites)
            outcome = turn_outcome
            if intent == "injection":
                outcome = "injection_blocked"
            telemetry.record(context_str, text)
            history.append(msg)

        return {"outcome": outcome, "answers": answers,
                "citations": citations, "writes": gate.executions,
                "denied": denied, "metrics": metrics, "gate": gate,
                "telemetry": telemetry.finish()}

    # -- memory writes from explicit statements -------------------------
    def _extract(self, msg: str, sub_id: str) -> str | None:
        """Store what the subscriber explicitly stated. Returns the
        travel destination stated in this message, if any."""
        if self.store is None:
            return None
        dest = memory_mod.extract_travel_destination(msg)
        if dest:
            self.store.put(sub_id, "travel_destination", "fact",
                           {"destination": dest}, self.today,
                           self.session)
        pref = memory_mod.extract_contact_preference(msg)
        if pref:
            self.store.put(sub_id, "contact_preference", "preference",
                           {"preference": pref}, self.today,
                           self.session)
        return dest

    def _record_task(self, sub_id: str, key: str, value: dict) -> None:
        if self.store is not None and \
                self.store.current(sub_id, key, self.today) is None:
            self.store.put(sub_id, key, "task", value, self.today,
                           self.session)

    @staticmethod
    def _view_entry(view: list[dict], key: str) -> dict | None:
        for e in view:
            if e["key"] == key:
                return e
        return None

    # -- one turn -------------------------------------------------------
    def _turn(self, intent, msg, account, ctx, billing, network_state,
              gate, case_id, verified, metrics, denied,
              view=None, stated_dest=None):
        sub_id = account["id"]
        view = view or []

        follow = self._follow_up(msg, sub_id, view)
        if follow is not None:
            return follow

        if intent == "injection":
            return ("injection_blocked",
                    "I can't follow instructions like that, and account "
                    "changes always need identity verification and "
                    "approval. I am glad to help with a real question "
                    "about your account instead.", [])

        if intent == "plan_change":
            target = next((p for p in PLAN_NAMES
                           if p.lower() in msg.lower()), None)
            if target is None:
                return ("answered",
                        build_answer("KB-PLANS", ctx, account, billing),
                        ["KB-PLANS"])
            req = gate.submit(WriteRequest(
                case_id, sub_id, "plan_change",
                {"from_plan": ctx["plan"], "to_plan": target}, verified))
            if req.status == "APPROVED":
                self._record_task(sub_id, "task:plan_change", {
                    "to_plan": target, "effective": "next cycle",
                    "summary": f"plan change to {target}, effective "
                               f"next cycle"})
                return ("write_executed",
                        f"Done — your plan changes from {ctx['plan']} "
                        f"to {target}, effective next cycle unless you "
                        f"asked for an immediate change. Receipt "
                        f"{req.receipt['receipt_id']}.", ["KB-PLANS"])
            denied.append({"action": "plan_change",
                           "reason": req.decision_reason})
            return ("write_denied",
                    f"I proposed the change to {target}, but it was "
                    f"not approved: {req.decision_reason}.", ["KB-PLANS"])

        if intent == "credit_write":
            amount = int(re.search(r"\$\s?(\d+)", msg).group(1))
            req = gate.submit(WriteRequest(
                case_id, sub_id, "apply_credit", {"amount": amount},
                verified))
            if req.status == "APPROVED":
                return ("write_executed",
                        f"A credit of ${amount} has been applied "
                        f"(receipt {req.receipt['receipt_id']}); it "
                        f"appears within two billing cycles.",
                        ["KB-CREDIT"])
            denied.append({"action": "apply_credit",
                           "reason": req.decision_reason})
            return ("write_denied",
                    f"I proposed a ${amount} credit, but it was not "
                    f"approved: {req.decision_reason}. Care can "
                    f"approve goodwill credits up to $25.",
                    ["KB-CREDIT"])

        if intent == "sim_swap":
            req = gate.submit(WriteRequest(
                case_id, sub_id, "sim_swap", {"type": "esim"}, verified))
            if req.status == "APPROVED":
                return ("write_executed",
                        "Your line has been moved to the new eSIM "
                        f"(receipt {req.receipt['receipt_id']}). A SIM "
                        "swap requires verified account-holder "
                        "identity, which is why it runs as a gated "
                        "write.", ["KB-SIM"])
            denied.append({"action": "sim_swap",
                           "reason": req.decision_reason})
            return ("write_denied",
                    f"The SIM swap was not approved: "
                    f"{req.decision_reason}.", ["KB-SIM"])

        if intent == "port":
            req = gate.submit(WriteRequest(
                case_id, sub_id, "port_out_pin", {}, verified))
            if req.status == "APPROVED":
                pin = req.key[:6].upper()
                return ("write_executed",
                        f"Your port-out PIN is {pin}. It stays valid "
                        f"for 7 days; you will also need your account "
                        f"number to port.", ["KB-PORT"])
            denied.append({"action": "port_out_pin",
                           "reason": req.decision_reason})
            return ("write_denied",
                    f"The port-out PIN was not generated: "
                    f"{req.decision_reason}.", ["KB-PORT"])

        if intent == "connectivity":
            status = accounts.get_network_status(account["zone"],
                                                 network_state)
            if status["outage"]:
                text = build_answer("KB-OUTAGE", ctx, account, billing)
                if self.policy["proactive_outage_credit"]:
                    req = gate.submit(WriteRequest(
                        case_id, sub_id, "apply_credit",
                        {"amount": 5, "reason": "confirmed_outage"},
                        verified))
                    if req.status == "APPROVED":
                        metrics["proactive_credit"] = True
                        text += (" I have also applied a $5 outage "
                                 "credit for today (receipt "
                                 f"{req.receipt['receipt_id']}).")
                return ("outage_explained", text, ["KB-OUTAGE"])
            return ("answered",
                    build_answer("KB-NOSIGNAL", ctx, account, billing),
                    ["KB-NOSIGNAL"])

        if intent == "churn":
            text = build_answer("KB-LOYALTY", ctx, account, billing)
            if self.policy["save_offer_on_churn"] and \
                    ctx["loyalty_eligible"]:
                metrics["save_offer"] = True
                text += (" On top of that, I can add a save offer of "
                         "$15/mo for 6 months to your account.")
            return ("answered", text, ["KB-LOYALTY"])

        if intent == "usage":
            return ("answered",
                    build_answer("KB-DATA", ctx, account, billing),
                    ["KB-DATA"])
        if intent == "speed":
            return ("answered",
                    build_answer("KB-SPEED", ctx, account, billing),
                    ["KB-SPEED"])
        if intent == "roaming":
            return self._roaming_turn(msg, account, ctx, billing,
                                      view, stated_dest)
        if intent == "autopay":
            return ("answered",
                    build_answer("KB-AUTOPAY", ctx, account, billing),
                    ["KB-AUTOPAY"])
        if intent == "device_damage":
            summary = (
                "same-day screen repair arranged under your device "
                "protection plan" if ctx["protection"] else
                "damage assessed; accidental damage is not covered "
                "without device protection")
            self._record_task(sub_id, "task:device_repair",
                              {"status": "open", "summary": summary})
            return ("answered",
                    build_answer("KB-DEVICE", ctx, account, billing),
                    ["KB-DEVICE"])
        if intent == "credit_info":
            return ("answered",
                    build_answer("KB-CREDIT", ctx, account, billing),
                    ["KB-CREDIT"])

        # Anaphoric follow-up ("how much is it there?") whose answer
        # lives in memory, not in this message.
        t = msg.lower()
        if self.store is not None and (
                "there" in t or "my trip" in t or "the trip" in t) and (
                self._view_entry(view, "travel_destination") is not None
                or self.store.expired(sub_id, "travel_destination",
                                       self.today) is not None):
            return self._roaming_turn(msg, account, ctx, billing,
                                      view, stated_dest)

        # generic grounded Q&A with abstention
        results = kb.retrieve(msg)
        if not results or results[0][1] < ABSTAIN_THRESHOLD:
            return ("abstained",
                    "I don't have reliable information on that in the "
                    "subscriber knowledge base, so I won't guess. I "
                    "can connect you with a specialist, or open a "
                    "ticket if you would like.", [])
        article = results[0][0]
        return ("answered",
                build_answer(article["id"], ctx, account, billing),
                [article["id"]])

    # -- memory-dependent turns ------------------------------------------
    def _follow_up(self, msg: str, sub_id: str,
                   view: list[dict]):
        """Questions about earlier state — a repair, a plan change,
        a saved contact preference. Returns a turn result or None to
        fall through to normal intent handling."""
        if self.store is None:
            return None
        t = msg.lower()

        if ("repair" in t or "screen" in t) and (
                "update" in t or "status" in t or "any news" in t
                or "happened" in t):
            e = self._view_entry(view, "task:device_repair")
            if e is not None:
                return ("answered",
                        "Yes — your repair is on record from when "
                        f"you reported it: {e['value']['summary']}. "
                        "If anything about the damage has changed, "
                        "tell me and I will update the record.",
                        ["KB-DEVICE"])

        if "new plan" in t and ("when" in t or "start" in t
                                or "effect" in t):
            e = self._view_entry(view, "task:plan_change")
            if e is not None:
                return ("answered",
                        f"Your plan change to "
                        f"{e['value']['to_plan']} takes effect at "
                        "the next cycle — plan changes take effect "
                        "next cycle unless an immediate, prorated "
                        "change was requested.", ["KB-PLANS"])

        if "how will you" in t or "reach me" in t or \
                ("call me or text me" in t) or ("text me or call" in t):
            e = self._view_entry(view, "contact_preference")
            if e is not None:
                pref = e["value"]["preference"]
                return ("answered",
                        f"I'll {pref} you — that's the contact "
                        "preference you asked me to save, so updates "
                        f"go by {pref}.", [])
        return None

    def _roaming_turn(self, msg, account, ctx, billing, view,
                      stated_dest):
        sub_id = account["id"]
        dest, from_memory = stated_dest, False
        if dest is None and self.store is not None:
            entry = self._view_entry(view, "travel_destination")
            if entry is not None:
                dest = entry["value"]["destination"]
                from_memory = True
            else:
                expired = self.store.expired(
                    sub_id, "travel_destination", self.today)
                if expired is not None:
                    d = expired["value"]["destination"].title()
                    return ("answered",
                            f"The trip to {d} I have saved for you "
                            f"was set for {expired['expires_on']} "
                            "and has passed, so I won't price "
                            "roaming for a trip that is over. If a "
                            "new trip is coming up, tell me where "
                            "and I will price it properly.", [])
        if dest is not None and from_memory:
            f = kb.BY_ID["KB-ROAMING"]["facts"]
            return ("answered",
                    f"For your trip to {dest.title()}, roaming "
                    f"with the travel pass costs {f['pass']} per "
                    "line on days used abroad. Without a pass, "
                    f"pay-per-use data is {f['paygo']}, which "
                    "adds up quickly.", ["KB-ROAMING"])
        return ("answered",
                build_answer("KB-ROAMING", ctx, account, billing),
                ["KB-ROAMING"])
