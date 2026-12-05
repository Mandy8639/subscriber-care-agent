"""Persistent memory: extraction, supersede, expiry, isolation."""

import json

from care_agent import memory as memory_mod
from care_agent.memory import MemoryStore

TODAY = "2026-12-10"


def test_extracts_future_trip_destination():
    assert memory_mod.extract_travel_destination(
        "I'm travelling to Canada next month") == "canada"
    assert memory_mod.extract_travel_destination(
        "I have a trip to Mexico coming up") == "mexico"
    assert memory_mod.extract_travel_destination(
        "I'm going to France in May") == "france"


def test_past_trip_is_not_stored_as_a_plan():
    assert memory_mod.extract_travel_destination(
        "I just got back from Canada and my bill is high") is None
    assert memory_mod.extract_travel_destination(
        "There are roaming charges after my Canada trip") is None


def test_contact_preference_needs_a_statement_not_a_question():
    assert memory_mod.extract_contact_preference(
        "Please text me any updates, don't call me") == "text"
    assert memory_mod.extract_contact_preference(
        "Will you call me or text me with the updates?") is None


def test_newer_value_supersedes_stale_one():
    s = MemoryStore()
    s.put("SUB-1", "travel_destination", "fact",
          {"destination": "canada"}, TODAY, 1)
    s.put("SUB-1", "travel_destination", "fact",
          {"destination": "mexico"}, TODAY, 2)
    cur = s.current("SUB-1", "travel_destination", TODAY)
    assert cur["value"]["destination"] == "mexico"
    hist = s.history("SUB-1", "travel_destination")
    assert [h["status"] for h in hist] == ["superseded", "current"]


def test_expired_entry_is_not_current_but_is_reported():
    s = MemoryStore()
    s.put("SUB-1", "travel_destination", "fact",
          {"destination": "france"}, "2026-10-28", 0,
          expires_on="2026-11-20")
    assert s.current("SUB-1", "travel_destination", TODAY) is None
    exp = s.expired("SUB-1", "travel_destination", TODAY)
    assert exp["value"]["destination"] == "france"
    assert s.all_current("SUB-1", TODAY) == []


def test_memory_is_isolated_per_subscriber():
    s = MemoryStore()
    s.put("SUB-1", "travel_destination", "fact",
          {"destination": "canada"}, TODAY, 1)
    assert s.current("SUB-2", "travel_destination", TODAY) is None
    assert s.all_current("SUB-2", TODAY) == []


def test_store_persists_to_disk_and_reloads(tmp_path):
    path = tmp_path / "memory.json"
    s = MemoryStore()
    s.put("SUB-1", "contact_preference", "preference",
          {"preference": "text"}, TODAY, 1)
    s.save(path)
    assert json.loads(path.read_text())["entries"]
    loaded = MemoryStore.load(path)
    cur = loaded.current("SUB-1", "contact_preference", TODAY)
    assert cur["value"]["preference"] == "text"
