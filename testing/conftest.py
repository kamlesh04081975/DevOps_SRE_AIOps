import pytest

from core.app import App
from core.clock import ManualClock


@pytest.fixture
def app():
    return App(clock=ManualClock())


def issue(client="demo-retail", service="catalog-api", kind="alert", title="Error rate is high", **k):
    return {"client": client, "service": service, "kind": kind, "title": title, "source": "Test", **k}


def bad_release(app, client="demo-retail", service="catalog-api", **k):
    app.env.inject(client, {"type": "bad_release", "service": service, **k})
    return app.engine.submit(issue(client, service))


def coupon_fault(app, where="A.B"):
    app.env.inject("demo-retail", {"type": "code_defect", "service": "ordering-api", "feature": "coupons", "where": where})
    return app.engine.submit(issue(service="ordering-api", kind="bug", title="Coupon checkout error"))


def learn_coupon(app):
    i = coupon_fault(app)
    app.engine.approve(i["id"], "Asha", "lead_engineer")
    return app.engine.approve(i["id"], "Asha", "lead_engineer")
