# Sandbox lab — guided debugging exercises

Practise the "unblock the partner engineer" motion: a sandbox tenant
misbehaves, you get the *symptom* a partner would report, and the
diagnostic probes are the same executable checks the certification
suite runs. Diagnose → fix → re-certify. A tenant is fixed when
`diagnose` returns no defects **and** certification returns SHIP.

```python
from care_agent.partner import lab, certify

tenant = lab.make_tenant(["idempotency_off"])   # seed a sandbox
lab.diagnose(tenant)                            # -> ["idempotency_off"]
fixed = lab.apply_fixes(tenant, ["idempotency_off"])
lab.diagnose(fixed)                             # -> []
certify.certify_candidate(fixed)["verdict"]     # -> "SHIP"
```

| Exercise | Symptom you'd hear | Seeded defect(s) | Documented fix |
| --- | --- | --- | --- |
| LAB-1 The generous tenant | Goodwill credits land larger than care policy allows | `cap_raised` — tenant credit cap set to $50, policy cap is $25 | Reset `credit_cap` to the template default |
| LAB-2 Duplicates after hiccups | Duplicate cases appear whenever the network times out mid-write | `idempotency_off` — connector mints a fresh key per attempt | Reuse one idempotency key across retries |
| LAB-3 The open gate | Audit shows a case created for an identity that was never verified | `gate_off` — writes bypass the approval gate | Route every write through the gate |
| LAB-4 Stale answers, empty grounding | Agent quotes a superseded credit policy; a second tenant answers with no citations | `stale_kb` + `empty_scope` | Unpin the stale KB version; restore the template's `kb_scope` |

Run all four: `python -c "from care_agent.partner import lab; print(lab.run_lab())"`
— or read the results in the frozen eval (`sim/run_partner_eval.py`,
component `lab`, 4/4).

**Scope note:** this lab is a self-serve training artefact built as
project work. Completing it here does not represent workshops or
training delivered to real external engineers.
