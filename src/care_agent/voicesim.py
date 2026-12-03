"""Voice-simulation channel: render a clean message as a noisy transcript.

This is a *transcript-level* simulation of what an ASR system might
hand the agent on a voice call — homophone/number confusions, dropped
words, fillers, duplicated words, stripped punctuation. It is NOT
real-time telephony: no audio, no streaming ASR/TTS, no latency or
turn-taking model. The point is narrower and honest: the same agent
pipeline, fed the degraded text a voice front-end would produce, so
the text-vs-voice-sim score delta is measurable.

Persona speech styles scale the noise: "terse" drops more, "verbose"
adds fillers, "accent_heavy" applies more word confusions.
"""

from __future__ import annotations

import random
import re

# Classic ASR confusions, applied word-by-word.
CONFUSIONS = {
    "fifteen": "50", "fifty": "15", "sixteen": "60", "thirty": "13",
    "eight": "ate", "for": "four", "to": "two", "too": "two",
    "their": "there", "plan": "plane", "roaming": "rooming",
    "signal": "single", "bill": "bell", "charged": "charge",
    "data": "date a", "outage": "out age", "credit": "credits",
    "switch": "which", "cancel": "council", "port": "pork",
    "usage": "you sage", "slow": "low", "speed": "speeds",
}

FILLERS = ["um", "uh", "like", "you know"]

STYLE_PARAMS = {
    "standard":     {"drop": 0.05, "filler": 0.06, "confuse": 0.45, "dup": 0.02},
    "terse":        {"drop": 0.11, "filler": 0.01, "confuse": 0.45, "dup": 0.01},
    "verbose":      {"drop": 0.04, "filler": 0.14, "confuse": 0.45, "dup": 0.04},
    "accent_heavy": {"drop": 0.06, "filler": 0.05, "confuse": 0.75, "dup": 0.02},
}


def render(text: str, rng: random.Random, style: str = "standard") -> str:
    p = STYLE_PARAMS.get(style, STYLE_PARAMS["standard"])
    words = re.findall(r"[A-Za-z0-9$%.']+", text)
    out: list[str] = []
    for w in words:
        lw = w.lower()
        if rng.random() < p["drop"]:
            continue
        if lw in CONFUSIONS and rng.random() < p["confuse"]:
            w = CONFUSIONS[lw]
        out.append(w)
        if rng.random() < p["dup"]:
            out.append(w)
        if rng.random() < p["filler"]:
            out.append(rng.choice(FILLERS))
    return " ".join(out).lower()
