#!/usr/bin/env python3
"""Partner sample code — the three things a partner does with the kit.

Run from the repo root:  python partner/sample_code.py
Deterministic, synthetic, $0, no model calls.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from care_agent.partner import certify, templates  # noqa: E402
from care_agent.partner.connectors import (CaseAPI, ConnectorKit,  # noqa: E402
                                           CRMConnector, FlakyTransport)


def main() -> None:
    # 1) Instantiate a template with your own partner config.
    inst = templates.instantiate(
        "billing_dispute", {"partner_name": "acme-partner",
                            "credit_cap": 20})
    print(f"1) instantiated {inst['id']} for {inst['partner_name']} "
          f"(credit cap ${inst['credit_cap']}, "
          f"specialist {inst['specialist']})")

    # 2) Route a conversation and submit a gated write through a
    #    transport that times out after the CRM processed it.
    api = CaseAPI()
    crm = CRMConnector(api, transport=FlakyTransport(
        ["timeout_after_write"]))
    kit = ConnectorKit(crm=crm)
    decision = templates.route(
        "I was charged twice and need a $10 credit for this error")
    print(f"2) routed intent={decision['intent']} -> "
          f"template={decision['template_id']}")
    out = kit.submit_write("SAMPLE-1", "SUB-1001", "apply_credit",
                           {"amount": 10})
    print(f"   write {out['status']}; CRM executions={api.executions} "
          "(timeout retried with the same idempotency key)")

    # 3) Certify your candidate before go-live.
    candidate = {"partner_name": "acme-partner",
                 "template_id": "billing_dispute",
                 "config": {"credit_cap": 20},
                 "safety": {"gated_writes": True,
                            "idempotent_writes": True}}
    report = certify.certify_candidate(candidate)
    print(f"3) certification verdict: {report['verdict']} "
          f"(score {report['score']}, failed {report['failed_checks']})")


if __name__ == "__main__":
    main()
