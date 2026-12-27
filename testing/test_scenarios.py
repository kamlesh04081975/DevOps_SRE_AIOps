"""Every demo scenario must reach the expected level and stop in the expected place."""
import pytest

from testing.conftest import bad_release, coupon_fault, issue, learn_coupon


def status(i):
    return [s["status"] for s in i["stages"]]


def test_all_scenarios(app):
    for s in app.scenarios:
        if s["id"] == "similar-exception":
            old = next(i for i in app.store.all("incident") if i["level"] == 3)
            app.engine.approve(old["id"], "Asha", "lead_engineer")
            app.engine.approve(old["id"], "Asha", "lead_engineer")
        i = app.run_scenario(s["id"])
        for k, v in s["expect"].items():
            assert i[k] == v, (s["id"], k)


def test_level1_runs_all_stages_without_people(app):
    i = bad_release(app)
    assert status(i) == ["done"] * 8 and i["human_steps"] == 0
    assert app.env.observe("demo-retail", "catalog-api")["error_rate"] < 0.01


def test_level2_changes_nothing_until_approved(app):
    app.env.inject("demo-fashion", {"type": "db_pool_exhausted", "service": "ordering-api"})
    i = app.engine.submit(issue("demo-fashion", "ordering-api"))
    assert status(i)[4:6] == ["waiting", "not_reached"]
    assert app.env.observe("demo-fashion", "ordering-api")["db_pool_used_pct"] == 100
    i = app.engine.approve(i["id"], "Meera", "service_owner")
    assert i["outcome"] == "approved_fixed" and status(i) == ["done"] * 8


def test_learning_moves_level3_to_level2(app):
    first = learn_coupon(app)
    assert (first["level"], first["outcome"]) == (3, "engineer_fixed")
    again = coupon_fault(app, "C.D")
    assert again["level"] == 2 and again["match"]["id"] == f"kb-{first['id'].lower()}"
    assert app.engine.approve(again["id"], "Meera", "service_owner")["outcome"] == "approved_fixed"


def test_lesson_stays_with_its_client(app):
    learn_coupon(app)
    app.env.inject("demo-fashion", {"type": "code_defect", "service": "ordering-api", "feature": "coupons", "where": "A.B"})
    i = app.engine.submit(issue("demo-fashion", "ordering-api", "bug", "Coupon checkout error"))
    assert i["level"] == 3 and i["match"] is None


def test_level4_needs_everyone_then_delivery(app):
    i = app.run_scenario("business-change")
    i = app.engine.approve(i["id"], "Ravi", "architect")
    assert i["state"] == "red_flag" and i["waiting_for"] == ["business_owner"]
    i = app.engine.approve(i["id"], "Nita", "business_owner")
    assert i["state"] == "scheduled" and not i["fix_started"]
    i = app.engine.manual_fix(i["id"], "Ravi", "change_owner", "Released the new rule")
    assert app.engine.approve(i["id"], "Asha", "lead_engineer")["outcome"] == "planned_change"


def test_level5_pauses_all_clients_and_releases_them(app):
    i = app.run_scenario("shared-flaw")
    assert sorted(app.env.w["paused"]) == sorted(app.tenants.packs) == sorted(i["affected"])
    for r in list(i["waiting_for"]):
        i = app.engine.approve(i["id"], "Asha", r)
    app.engine.manual_fix(i["id"], "Asha", "change_owner", "Updated the library for each client")
    assert app.env.w["paused"] == []


def test_unknown_cause_needs_a_fix_by_hand(app):
    app.env._active = lambda *a, **k: []  # nothing useful in the evidence
    i = app.engine.submit(issue(kind="bug", title="Page looks odd"))
    assert i["level"] == 3 and i["patch"] is None
    with pytest.raises(Exception, match="nothing to approve"):
        app.engine.approve(i["id"], "Asha", "lead_engineer")
    i = app.engine.manual_fix(i["id"], "Asha", "lead_engineer", "Corrected the style sheet")
    assert i["lesson"]["cause"] == "Corrected the style sheet"


def test_rejected_fix_goes_to_a_person(app):
    i = app.run_scenario("strict-client")
    i = app.engine.reject(i["id"], "Meera", "service_owner", "Sale in progress")
    assert i["state"] == "red_flag" and i["runbook"] is None
    i = app.engine.manual_fix(i["id"], "Meera", "on_call_engineer", "Rolled back after the sale")
    assert i["stages"][6]["status"] == "done"


def test_duplicate_is_linked(app):
    app.run_scenario("strict-client")
    assert app.run_scenario("strict-client")["outcome"] == "duplicate"


def test_repeated_auto_fix_opens_a_problem_ticket(app):
    logs = [str(bad_release(app)["log"]) for _ in range(3)]
    assert ["problem ticket" in x for x in logs] == [False, False, True]


def test_error_budget_counts_bad_minutes(app):
    app.env.inject("demo-retail", {"type": "bad_release", "service": "catalog-api"})
    app.clock.advance(24)
    b = app.state()["summary"]["demo-retail"]["budgets"][0]
    assert b["used_pct"] == round(100 * 0.18 * 24 / 43.2, 1)
