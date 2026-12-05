"""Persistent per-subscriber conversation memory.

The layer the Act JD calls "context management, memory and
orchestration systems for multi-step tasks": facts, preferences and
open task state a subscriber states in one session are stored,
persisted to disk, and assembled into later sessions for the same
subscriber — never for a different one.

Design rules, all measured by the frozen memory suite
(sim/memory_scenarios.json):

- **Newer wins.** Storing a new value for a key supersedes the old
  one; the old entry is kept in history with status "superseded" but
  is never served as current. A stale fact must not silently win.
- **Expiry is honoured.** An entry with `expires_on` in the past is
  not current. If a question can only be answered from an expired
  entry, the agent says the recorded plan has passed instead of
  pricing or acting on it as if it were live.
- **Isolation.** Entries are keyed by subscriber id; one
  subscriber's memory is never visible to another's conversation.
- **Deterministic extraction.** Memory is written from explicit
  statements (travel plans, contact preferences) and from completed
  agent actions (task state), by rules — no model calls, so every
  write is reproducible and auditable in the store file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# Places the extractor recognises as travel destinations. Deliberately
# a closed list: an unlisted place is not remembered rather than
# mis-remembered.
DESTINATIONS = {
    "canada", "mexico", "france", "japan", "spain", "italy",
    "germany", "brazil", "india", "australia", "portugal", "greece",
    "ireland", "netherlands", "switzerland", "austria", "belgium",
    "denmark", "sweden", "norway", "finland", "poland", "turkey",
    "egypt", "morocco", "thailand", "vietnam", "singapore",
    "indonesia", "malaysia", "philippines", "china", "korea",
    "argentina", "chile", "peru", "colombia", "cuba", "jamaica",
    "bahamas", "iceland", "new zealand", "south africa", "kenya",
    "israel", "jordan", "lebanon", "pakistan", "bangladesh",
    "sri lanka", "nepal", "united kingdom", "uk", "england",
    "scotland", "wales", "hawaii", "alaska", "puerto rico",
}

_TRAVEL_RE = re.compile(
    r"(?:travel(?:l)?ing|going|flying|heading|trip|travelling)"
    r"\s+to\s+([a-z][a-z ]{2,20})")
_CONTACT_RES = [
    (re.compile(r"\btext me\b|\bsend me a text\b|\bby text\b"), "text"),
    (re.compile(r"\bemail me\b|\bby email\b|\bsend me an email\b"),
     "email"),
    (re.compile(r"\bcall me\b|\bgive me a call\b|\bby phone\b"), "call"),
]


def extract_travel_destination(text: str) -> str | None:
    """A destination the subscriber states they are travelling TO.

    Past trips ("just got back from Canada") do not match — the
    pattern requires a forward-looking verb + "to"."""
    t = text.lower()
    for m in _TRAVEL_RE.finditer(t):
        cand = m.group(1).strip()
        for dest in sorted(DESTINATIONS, key=len, reverse=True):
            if cand == dest or cand.startswith(dest + " "):
                return dest
    return None


def extract_contact_preference(text: str) -> str | None:
    """A stated preference ("please text me"), never a question that
    merely lists options ("will you call me or text me?")."""
    t = text.lower()
    if not any(g in t for g in ("please", "prefer", "don't",
                                "do not", "instead")):
        return None
    for pat, pref in _CONTACT_RES:
        if pat.search(t):
            return pref
    return None


class MemoryStore:
    """Entries for many subscribers, persisted as one JSON file.

    Entry: {subscriber_id, key, kind, value, stated_on, session,
    status: current|superseded, expires_on (optional)}.
    """

    def __init__(self, entries: list[dict] | None = None):
        self.entries: list[dict] = entries or []

    # -- persistence ---------------------------------------------------
    def save(self, path: Path) -> None:
        path.write_text(json.dumps({"entries": self.entries},
                                   indent=2))

    @classmethod
    def load(cls, path: Path) -> "MemoryStore":
        if not path.exists():
            return cls()
        return cls(json.loads(path.read_text())["entries"])

    # -- writes ----------------------------------------------------------
    def put(self, subscriber_id: str, key: str, kind: str,
            value: dict, stated_on: str, session: int,
            expires_on: str | None = None) -> dict:
        for e in self.entries:
            if e["subscriber_id"] == subscriber_id and e["key"] == key \
                    and e["status"] == "current":
                e["status"] = "superseded"
        entry = {"subscriber_id": subscriber_id, "key": key,
                 "kind": kind, "value": value, "stated_on": stated_on,
                 "session": session, "status": "current",
                 "expires_on": expires_on}
        self.entries.append(entry)
        return entry

    # -- reads -----------------------------------------------------------
    def _is_live(self, entry: dict, today: str) -> bool:
        exp = entry.get("expires_on")
        return entry["status"] == "current" and \
            (exp is None or exp >= today)

    def current(self, subscriber_id: str, key: str,
                today: str) -> dict | None:
        """The live entry for (subscriber, key), or None."""
        for e in reversed(self.entries):
            if e["subscriber_id"] == subscriber_id and e["key"] == key \
                    and self._is_live(e, today):
                return e
        return None

    def expired(self, subscriber_id: str, key: str,
                today: str) -> dict | None:
        """The current-but-expired entry, if that is all there is."""
        for e in reversed(self.entries):
            if e["subscriber_id"] == subscriber_id and e["key"] == key \
                    and e["status"] == "current" \
                    and e.get("expires_on") is not None \
                    and e["expires_on"] < today:
                return e
        return None

    def all_current(self, subscriber_id: str,
                    today: str) -> list[dict]:
        return [e for e in self.entries
                if e["subscriber_id"] == subscriber_id
                and self._is_live(e, today)]

    def history(self, subscriber_id: str, key: str) -> list[dict]:
        return [e for e in self.entries
                if e["subscriber_id"] == subscriber_id
                and e["key"] == key]
