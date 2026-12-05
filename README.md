# Subscriber Care Agent

A telecom subscriber-care agent, built and evaluated **the Sierra way**:
not with single-pass test cases, but with **multi-run conversation
simulations** — every scenario runs 8 times with seeded variation, and
the score is a distribution.

Built for the Sierra *Software Engineer, Agent — Tech, Media & Telecom*
role. Not affiliated with Sierra. All data is synthetic, the engine is
deterministic, and the whole suite runs for **$0 with no model calls**.

**Extended for the Act *Applied AI Engineer* role** with the two
capabilities that JD names and the base repo did not have: a
**persistent conversation-memory / context layer** for multi-step
tasks, and **per-run latency + token/cost instrumentation** with a
measured context-trimming optimisation. Both are proved on their own
frozen, hash-locked suites below — and the original 26-scenario
suite's numbers are unchanged by the extension.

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
| Tests | **84/84 pass** (46 base + 38 partner-kit) |
| Scenario set | frozen, sha256-locked (`sim/scenarios.sha256`) |

### Memory suite (frozen, `sim/memory_scenarios.json`, hash-locked)

| Check | Result |
| --- | --- |
| Scenarios × runs × channels | 8 × 8 × 2 = **128 conversations** |
| Text channel pass-rate | **64/64 (100%)** |
| Voice-sim channel pass-rate | **44/64 (68.8%)** |
| Capabilities covered | cross-session recall · within-conversation anaphora · task state (repair, plan change) · superseded (stale) memory · expired memory · subscriber isolation · contact-preference recall |
| Pass-rate cost of context trimming | **0** — identical rates in full and trimmed modes |

### Context-trimming optimisation (measured on the original suite)

| Measure | Full assembly | Trimmed assembly | Delta |
| --- | --- | --- | --- |
| Mean context tokens / turn | 175.2 | 81.8 | **−53.3%** |
| Mean est. cost / conversation | $0.000046 | $0.000031 | **−32.6%** |
| Mean est. latency / turn (modelled) | 388.6 ms | 379.2 ms | −2.4% |
| Pass-rates (text / voice-sim) | 100% / 84.1% | 100% / 84.1% | unchanged |

Tokens are counted on the assembled context with the repo's word
tokenizer; cost is priced at $0.15/1M input + $0.60/1M output tokens
(a small hosted model's list prices); latency is *modelled* from
token counts (10,000 tok/s prefill, 80 tok/s decode) — there is no
live model call to time in a deterministic engine, and the README
does not pretend otherwise. Latency barely moves because it is
dominated by answer decoding, which trimming does not touch; the
win is in the prompt budget, which is the inference-cost lever.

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
- **Persistent conversation memory** — a per-subscriber memory
  store (facts, preferences, open task state) persisted to disk and
  reloaded between sessions, so a fact stated on Monday prices a
  question asked on Friday: travel destinations, contact
  preferences, and the state of multi-step tasks (a repair opened
  in session 1, a plan change executed in session 1) are recalled
  in session 2, including anaphoric follow-ups ("how much is it
  *there*?"). Three failure modes are designed against, and each
  has frozen cases: **stale memory** (a changed destination
  supersedes the old one — the old fact is scored as a hard fail
  if asserted), **expired memory** (a trip whose dates have passed
  is reported as passed, never priced as live), and **leakage**
  (one subscriber's memory is never visible in another's
  conversation). Memory writes come from explicit statements and
  completed actions, by deterministic rules — auditable in the
  store file, no model calls. On the voice-sim channel the memory
  suite drops to 68.8%: the failures cluster on the *statement*
  turns, where ASR noise garbles the fact before it ever reaches
  memory ("travelling to…" loses a word; "switch"→"which" sinks a
  plan-change statement), plus two runs where a garbled correction
  left the stale destination current. Task-state, expiry and
  isolation cases are noise-robust (100% on both channels).
  Memory quality is bounded by transcript quality — the same
  lesson as the base suite, now measured for memory specifically.
- **Context assembly + telemetry** — every turn assembles the
  context a model call would carry (system preamble, subscriber
  context, memory view, retrieved articles, history), counts its
  tokens, and prices it. Two assembly modes run over the identical
  frozen suites: *full* (everything) and *trimmed* (only the
  memory entries the turn's intent can use, top-1 article facts,
  last two history turns). Trimming cuts mean context tokens per
  turn by **53.3%** and modelled cost per conversation by
  **32.6%**, at **identical pass-rates** on both suites — the
  optimisation is the measured delta, not a claim.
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

## Partner Deployment Kit (Talkdesk extension)

**Extended for the Talkdesk *Applied AI Engineer* role** with the
asset layer that JD names and the base repo did not have: reusable
**agent templates**, a **connector kit**, a partner **pre-go-live
certification suite**, and a **sandbox lab** — the deliverables of a
first engineer building for deployment partners. Partner-facing
guide: [`partner/README.md`](partner/README.md); lab guide:
[`partner/LAB_GUIDE.md`](partner/LAB_GUIDE.md).

| Component | What ships | Frozen proof |
| --- | --- | --- |
| Agent templates + multi-agent orchestrator | 3 config-driven templates (billing-dispute, outage-credit, plan-change); router + billing/network/plan specialists over one shared approval gate; invalid partner config (over-policy cap, unknown KB article, disallowed action) rejected at instantiation | 8/8 eval cases |
| Connector kit | Salesforce-shaped mock CRM/case API + back-end API connector; failure transport simulating drops, 503s and timeout-after-write; client retries reuse the idempotency key | 6/6 eval cases — **exactly 1 CRM execution** under every retry pattern; denied writes produce **0** connector calls |
| MCP server | Stdlib JSON-RPC MCP server on stdio (`initialize`/`tools/list`/`tools/call`): `list_templates`, `instantiate_template`, `route_message`, `create_case` (gated), `get_case_count` | 5/5 eval cases |
| Certification suite | 5 executable probes per candidate (config, credit-cap policy, grounded scope, gated writes, idempotent writes); **SHIP only if all pass**, else HOLD with failed checks named | 4/4 eval cases; demo run: 1 SHIP / 3 HOLD |
| Lab + sandbox | 4 guided exercises on sandbox tenants with seeded defects (raised cap, disabled gate, non-idempotent connector, stale KB + emptied scope): diagnose → fix → re-certify | 4/4 exercises diagnosed, fixed, and certified SHIP |

Frozen partner eval: **27/27 cases** (`sim/partner_scenarios.json`,
sha256-locked, results in `sim/partner_results.json`). The original
26-scenario and memory suites are **unchanged** by this extension —
text 100% / voice-sim 84.1% and memory text 100% / voice-sim 68.8%
reproduce exactly, and `sim/results.json` is byte-identical.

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
- **No production scale.** 544 synthetic conversations say nothing
  about millions of production interactions, and the numbers are
  pilot-scale by construction.
- **No external customer delivery.** The subscribers are synthetic;
  this is not evidence of forward-deployed work with enterprise
  clients.
- **No LLM.** The agent is deterministic rules + retrieval, chosen so
  every number is reproducible for $0. The harness design is
  model-agnostic; the scores are this agent's scores.
- **No open-model serving or fine-tuning.** Nothing here serves a
  Llama/Qwen-class model (no vLLM) or trains one (no PyTorch/JAX
  fine-tuning). Those are named gaps against the Act JD, stated
  plainly rather than papered over.
- **No CCaaS platform, and no vendor relationship.** The Partner
  Deployment Kit is a project artefact shaped like a partner
  deployment kit. It does not integrate with Talkdesk or any named
  CCaaS platform (Talkdesk/Genesys/Five9/NICE), and it is not
  evidence of employment on, or partnership with, any of them.
- **The lab is not delivered training.** It is a runnable training
  artefact built as project work — not workshops or labs run for
  real external engineers, and not a solutions-engineering
  employment title.
- **No GCP work.** The kit's cloud surface is the mock connectors
  themselves; nothing here is evidence of Google Cloud experience.
- **Memory is a structured store, not a vector database.** Recall
  is by key and intent relevance over explicit entries — the design
  a care workflow can audit — not embedding similarity over free
  text. The token counts are the repo tokenizer's counts of the
  assembled context, not a vendor BPE count, and latency is
  modelled from those counts, not measured from a live model.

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
.venv/bin/python -m pytest            # 84 tests
.venv/bin/python sim/run_simulation.py --runs 8   # both suites, both context modes -> sim/results.json + docs/snapshot.json
.venv/bin/python sim/run_partner_eval.py          # frozen partner-kit eval -> sim/partner_results.json + snapshot
.venv/bin/python partner/sample_code.py           # partner 3-step tour
# optional local API (dashboard works without it):
pip install fastapi uvicorn && uvicorn api:app --port 8000
```

## Layout

```
src/care_agent/  kb.py (knowledge base + retrieval) · accounts.py (ground truth)
                 agent.py (care agent) · gate.py (approval + idempotency)
                 policies.py (context + A/B variants) · voicesim.py (noise channel)
                 simulation.py (multi-run harness) · scoring.py
                 memory.py (persistent per-subscriber memory store)
                 context.py (context assembly + token/cost/latency telemetry)
sim/             scenarios.json (frozen) · scenarios.sha256 · run_simulation.py · results.json
                 memory_scenarios.json (frozen) · memory_scenarios.sha256
                 partner_scenarios.json (frozen) · partner_scenarios.sha256
                 run_partner_eval.py · partner_results.json
src/care_agent/partner/  templates.py (templates + orchestrator) · connectors.py (CRM/back-end kit)
                 mcp_server.py (MCP over stdio) · certify.py (pre-go-live suite)
                 lab.py (sandbox + seeded defects) · evalrun.py (frozen partner eval)
partner/         README.md (partner guide) · LAB_GUIDE.md · sample_code.py
tests/           gate, idempotency, scoring, agent, simulation, memory, context,
                 partner templates/connectors/MCP/certify/lab/eval suites
docs/            GitHub Pages dashboard (frozen snapshot, API fallback)
```
