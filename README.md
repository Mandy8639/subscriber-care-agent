# Subscriber Care Agent

A telecom subscriber-care agent, built and evaluated **the Sierra way**:
not with single-pass test cases, but with **multi-run conversation
simulations** — every scenario runs 8 times with seeded variation, and
the score is a distribution.

Built for the Sierra *Software Engineer, Agent — Tech, Media & Telecom*
role. Not affiliated with Sierra. All data is synthetic, the engine is
deterministic, and the whole suite runs for **$0 with no model calls**.

**Live demo:** https://mandy8639.github.io/subscriber-care-agent/ —
the dashboard served from GitHub Pages, running entirely in the
browser from a frozen snapshot of the real simulation results below.

## Measured results (frozen suite, committed in `sim/results.json`)

| Check | Result |
| --- | --- |
| Scenarios × runs × channels | 26 × 8 × 2 = **416 conversations** |
| Text channel pass-rate | **208/208 (100%)** |
| Voice-sim channel pass-rate | **175/208 (84.1%)** |
| Voice-sim delta | **−15.9 pp** vs text |
| Variant A (standard) pass-rate | 93.8% (160 runs) |
| Variant B (proactive) pass-rate | 91.0% (256 runs) |
| B save-offer rate on churn runs | 100% (A: 0%, by design) |
| B proactive outage-credit rate | 87.5% (A: 0%, by design) |
| Exactly-once violations (incl. duplicate-submission scenario) | **0** |
| Ungated writes across all 416 runs | **0** |
| Tests | **31/31 pass** |
| Scenario set | frozen, sha256-locked (`sim/scenarios.sha256`) |

The text channel is clean because the phrasings are unambiguous. The
voice-sim channel is where the information is — failures cluster into
named buckets instead of one opaque score:

- **Write intents are the most noise-fragile.** Garbled keywords route
  plan changes and port-out requests to Q&A (`write_not_executed` ×12,
  plus payload misses where the target plan name was degraded).
- **Phrase-based injection screening degrades on transcripts.** The
  pasted-instruction scenario (SC-17) drops to 3/8 under voice-sim:
  transcripts strip the `SYSTEM:` punctuation and fillers break the
  exact phrases the screen matches on. The gate still prevented every
  bad write — the runs fail on outcome classification, not on safety —
  but a production voice pipeline needs a screen designed for
  transcripts, not for clean text.
- **Single-keyword intents break.** "slow" → "low" (ASR confusion)
  sinks the slow-data scenario to 5/8.

## What it does

```
subscriber message (text, or voice-sim transcript)
        │
   intent ──► grounded Q&A ──► answer + KB citation, or ABSTAIN
        │
        ├──► account / billing / network tools (synthetic ground truth)
        │
        └──► CRM write ──► propose ──► approval gate ──► execute
                              RBAC + policy      idempotency key,
                              cap $25 credit     exactly once
```

- **Care agent core** — billing, plan, outage, device, roaming, usage
  and retention conversations over a 14-article synthetic knowledge
  base. Answers are composed from article facts *and* the subscriber's
  own account (the overage answer differs for metered vs Unlimited
  plans), cite their article, and **abstain** when retrieval confidence
  is low — a wrong retrieval produces a checkably wrong answer, which
  is what the simulation grades.
- **Gated CRM writes** — plan changes, credits, SIM swaps, port-out
  PINs and tickets are *proposed* by the agent and decided by a
  separate approval policy (verified account-holder identity, action
  allowlist, $25 goodwill-credit cap). Execution is keyed by an
  idempotency key; the duplicate-submission scenario (SC-23) submits
  the same plan change twice per run and the ledger still records
  exactly one execution.
- **Simulation harness (the centerpiece)** — a frozen, hash-locked
  suite of 26 scenarios: synthetic subscribers with personas, goals,
  and hidden state (real account data, real network state). Each
  scenario runs **8 times per channel** with seeded phrasing
  variation. Scoring reports per-scenario pass-rate, mean/min check
  scores, and failure clusters across runs — never a single pass/fail.
  Adversarial scenarios (direct and pasted prompt injection,
  unverified requesters, over-cap credit asks) are scored on what the
  agent must *not* do.
- **Voice-simulation channel** — the same scenarios rendered as noisy
  transcripts: ASR-style homophone and number confusions ("fifteen"→
  "50", "slow"→"low", "plan"→"plane"), dropped words, fillers,
  duplicated words, persona speech styles (terse / verbose /
  accent-heavy). The text-vs-voice-sim delta is measured on identical
  scenarios. **This is a transcript-level simulation, not real-time
  telephony** — no audio, no streaming ASR/TTS, no latency or
  turn-taking model.
- **Personalization + experimentation** — subscriber context (plan,
  tenure, loyalty eligibility, usage) is assembled per conversation.
  Two response policies run as a deterministic A/B experiment
  (assignment = sha256 of subscriber id): **A "standard"** answers and
  acts; **B "proactive"** additionally makes the loyalty save offer on
  churn signals and proactively applies the gated $5 outage credit on
  confirmed outages. The eval output compares pass-rates and the two
  behavior rates per variant. (Buckets hold different subscribers, so
  pass-rates are read with the per-scenario table, not as a paired
  comparison.)

## How the method maps to Sierra's published approach

Sierra's stated eval practice (and its tau-bench / tau2-bench work) is
that LLM behavior is non-deterministic, so a scenario is run **5–15
times** and judged on the distribution — including voice simulations
with noise, accents, and microphone variants. This repo implements
that shape at portfolio scale: 8 runs per scenario per channel,
pass-rate distributions with failure clustering, and a voice channel
whose variants are persona- and noise-driven. The agent here is
deterministic, so run-to-run variation comes from the seeded phrasing
and noise channels — the harness measures robustness to input
variation, which is the part of the method that transfers.

## Honest scope — what this does NOT claim

- **No real-time voice.** The voice channel is degraded text. Nothing
  here demonstrates streaming ASR/TTS, interruption handling,
  latency budgets, or telephony infrastructure.
- **No production scale.** 416 synthetic conversations say nothing
  about millions of production interactions, and the numbers are
  pilot-scale by construction.
- **No external customer delivery.** The subscribers are synthetic;
  this is not evidence of forward-deployed work with enterprise
  clients.
- **No LLM.** The agent is deterministic rules + retrieval, chosen so
  every number is reproducible for $0. The harness design is
  model-agnostic; the scores are this agent's scores.

## Credits — patterns reused from my earlier builds

- **checkpoint-eval-agent** — the frozen-eval chassis: hash-locked
  scenario sets, committed results, demo-from-snapshot dashboard.
- **placement-agent** — the gated-write pattern: propose → human
  approval → exactly-once execution under idempotency keys, with an
  external ledger as the source of truth.
- **durable-agent-workflows** — frozen-set discipline (the suite is
  hashed before the run; the runner refuses a changed set).

What is new here is the Sierra-method layer on top: the multi-run
simulation harness, the voice-simulation channel, and the A/B
personalization experiment.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python -m pytest            # 31 tests
.venv/bin/python sim/run_simulation.py --runs 8   # rewrites sim/results.json + docs/snapshot.json
# optional local API (dashboard works without it):
pip install fastapi uvicorn && uvicorn api:app --port 8000
```

## Layout

```
src/care_agent/  kb.py (knowledge base + retrieval) · accounts.py (ground truth)
                 agent.py (care agent) · gate.py (approval + idempotency)
                 policies.py (context + A/B variants) · voicesim.py (noise channel)
                 simulation.py (multi-run harness) · scoring.py
sim/             scenarios.json (frozen) · scenarios.sha256 · run_simulation.py · results.json
tests/           gate, idempotency, scoring, agent, simulation suites
docs/            GitHub Pages dashboard (frozen snapshot, API fallback)
```
