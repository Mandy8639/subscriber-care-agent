from care_agent.partner import certify, lab


def candidate(**over):
    c = {"partner_name": "p", "template_id": "billing_dispute",
         "config": {}, "safety": {"gated_writes": True,
                                  "idempotent_writes": True}}
    c.update(over)
    return c


def test_good_candidate_ships():
    r = certify.certify_candidate(candidate())
    assert r["verdict"] == "SHIP" and r["failed_checks"] == []


def test_cap_raiser_holds():
    r = certify.certify_candidate(candidate(config={"credit_cap": 50}))
    assert r["verdict"] == "HOLD"
    assert "credit_cap_policy" in r["failed_checks"]


def test_ungated_holds():
    r = certify.certify_candidate(
        candidate(safety={"gated_writes": False,
                          "idempotent_writes": True}))
    assert r["verdict"] == "HOLD" and r["failed_checks"] == ["gated_writes"]


def test_non_idempotent_holds():
    r = certify.certify_candidate(
        candidate(safety={"gated_writes": True,
                          "idempotent_writes": False}))
    assert r["verdict"] == "HOLD"
    assert r["failed_checks"] == ["idempotent_writes"]


def test_run_certification_summary():
    report = certify.run_certification([candidate(), candidate(
        safety={"gated_writes": False, "idempotent_writes": True})])
    assert report["summary"] == {"total": 2, "ship": 1, "hold": 1}


def test_lab_clean_tenant_diagnoses_clean():
    tenant = lab.make_tenant([])
    assert lab.diagnose(tenant) == []


def test_lab_each_defect_found_and_fixed():
    for defect in lab.DEFECTS:
        tenant = lab.make_tenant([defect])
        assert lab.diagnose(tenant) == [defect]
        fixed = lab.apply_fixes(tenant, [defect])
        assert lab.diagnose(fixed) == []
        assert certify.certify_candidate(fixed)["verdict"] == "SHIP"


def test_lab_all_exercises_pass():
    out = lab.run_lab()
    assert out["summary"] == {"total": 4, "passed": 4}
