"""Things that must never happen."""
import pytest

from core.execution_engine import ActionRefused
from core.incident_engine import NotAllowed
from testing.conftest import bad_release, coupon_fault, issue, learn_coupon


def test_failed_fix_is_undone_and_loses_level1(app):
    i = bad_release(app, stubborn=True)
    assert i["state"] == "red_flag" and i["stages"][6]["status"] == "failed"
    assert app.env.w["releases"]["demo-retail/catalog-api"] == "1.5.0"  # put back as it was
    assert app.registry.get("demo-retail", "rollback-release")["level"] == 2
    assert app.registry.get("demo-fashion", "rollback-release")["level"] == 1
    with pytest.raises(NotAllowed):
        app.engine.approve(i["id"], "Meera", "on_call_engineer")


def test_malicious_log_is_ignored_and_secret_removed(app):
    i = app.run_scenario("malicious-log")
    assert i["quarantined"] == 1 and i["level"] == 2
    assert "hunter2" not in str(app.store.all("incident")) and i["runbook"]["id"] == "rollback-release"


def test_wrong_role_or_no_name_cannot_approve(app):
    i = app.run_scenario("db-pool")
    for who, role in (("Meera", "architect"), (" ", "service_owner")):
        with pytest.raises(NotAllowed):
            app.engine.approve(i["id"], who, role)


def test_second_approval_is_refused(app):
    i = app.run_scenario("db-pool")
    app.engine.approve(i["id"], "Meera", "service_owner")
    with pytest.raises(NotAllowed):
        app.engine.approve(i["id"], "Meera", "service_owner")


def test_kill_switch_stops_auto_and_approved_fixes(app):
    app.engine.kill_switch(True)
    i = bad_release(app)
    assert i["level"] == 2
    i = app.engine.approve(i["id"], "Meera", "service_owner")
    assert i["state"] == "red_flag" and not i["fix_started"]


def test_interrupted_fix_is_not_repeated(app):
    i = app.run_scenario("strict-client")
    i.update(state="running", stage=5, fix_started=True)
    app.store.put("incident", i["id"], i, i["client"])
    app.engine.resume()
    i = app.store.get("incident", i["id"])
    assert i["state"] == "red_flag" and "not repeated" in i["stages"][5]["summary"]


def test_interrupted_early_stage_continues(app):
    i = app.run_scenario("strict-client")
    i.update(state="running", stage=2, client="demo-grocery")
    app.store.put("incident", i["id"], i, i["client"])
    app.engine.resume()
    assert app.store.get("incident", i["id"])["state"] == "waiting"


def test_investigator_crash_stops_safely(app):
    app.engine.investigator.diagnose = lambda *a: 1 / 0
    i = bad_release(app)
    assert i["state"] == "red_flag" and i["stages"][2]["status"] == "failed"


ACT = {"type": "set_db_pool", "params": {"service": "ordering-api", "size": 200}}


def order(app, client="demo-retail", action=ACT):
    return app.engine.signer.sign(client, "INC-1", action, app.clock.now())


@pytest.mark.parametrize("change", ["tampered", "other client", "expired", "not allowed", "range", "service"])
def test_runner_refuses(app, change):
    o = order(app)
    if change == "tampered":
        o["action"] = {**ACT, "params": {**ACT["params"], "size": 250}}
    elif change == "other client":
        o = order(app, "demo-fashion")
    elif change == "expired":
        app.clock.advance(61)
    elif change == "not allowed":
        o = order(app, action={"type": "delete_database", "params": {"service": "ordering-api"}})
    elif change == "range":
        o = order(app, action={**ACT, "params": {**ACT["params"], "size": 9999}})
    else:
        o = order(app, action={**ACT, "params": {**ACT["params"], "service": "other"}})
    with pytest.raises(ActionRefused):
        app.engine.runners["demo-retail"].run(o)


def test_runner_uses_an_order_once(app):
    app.env.inject("demo-retail", {"type": "db_pool_exhausted", "service": "ordering-api"})
    o = order(app)
    app.engine.runners["demo-retail"].run(o)
    with pytest.raises(ActionRefused):
        app.engine.runners["demo-retail"].run(o)


def test_promotion_must_be_earned(app):
    learn_coupon(app)
    for n in range(5):
        with pytest.raises(NotAllowed):
            app.engine.promote("demo-retail", "disable-feature-coupons", "Asha")
        app.engine.approve(coupon_fault(app)["id"], "Meera", "service_owner")
    app.engine.promote("demo-retail", "disable-feature-coupons", "Asha")
    assert coupon_fault(app)["outcome"] == "auto_fixed"


def test_database_runbook_can_never_be_promoted(app):
    for _ in range(6):
        i = app.run_scenario("db-pool")
        app.engine.approve(i["id"], "Meera", "service_owner")
    with pytest.raises(NotAllowed):
        app.engine.promote("demo-fashion", "raise-db-pool", "Asha")


def test_unknown_client_or_service_is_refused(app):
    with pytest.raises(KeyError):
        app.engine.submit(issue("nobody"))
    with pytest.raises(ValueError):
        app.engine.submit(issue(service="nothing"))
