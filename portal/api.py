"""Portal API and dashboard. Run: uvicorn portal.api:api --port 8080

The demo portal has no sign-in. Keep it on your own machine until SSO is added.
"""
import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from core.app import App
from core.incident_engine import NotAllowed

HERE = Path(__file__).parent
gsc = App(db=os.environ.get("GSC_DB", "gsc.db"), use_env=True)
gsc.engine.background = True


@asynccontextmanager
async def lifespan(_):
    gsc.engine.resume()
    yield


api = FastAPI(title="GSaralCloud AI DevOps and SRE Framework", lifespan=lifespan)


@api.exception_handler(NotAllowed)
def not_allowed(_: Request, e: NotAllowed):
    return JSONResponse({"detail": str(e)}, 409)


@api.exception_handler(KeyError)
def not_found(_: Request, e: KeyError):
    return JSONResponse({"detail": str(e.args[0]) if e.args else "Not found"}, 404)


@api.exception_handler(ValueError)
def bad_value(_: Request, e: ValueError):
    return JSONResponse({"detail": str(e)}, 422)


class Person(BaseModel):
    who: str = Field(min_length=1, max_length=60)
    role: str
    note: str = Field("", max_length=400)


class Issue(BaseModel):
    client: str
    service: str
    title: str = Field(min_length=3, max_length=300)
    source: str = "API"
    kind: str = "bug"
    component: str | None = None
    ticket: str | None = Field(None, pattern=r"^[A-Z][A-Z0-9]+-\d+$")


class Switch(BaseModel):
    on: bool


class Promote(BaseModel):
    client: str
    runbook: str
    who: str = Field(min_length=1, max_length=60)


@api.get("/")
def dashboard():
    return FileResponse(HERE / "static/index.html")


@api.get("/api/health")
def health():
    return {"portal": "ok", "policy": gsc.policy.status(), "simulated": [k for k, v in gsc.simulated.items() if v]}


@api.get("/api/state")
def state():
    return gsc.state()


@api.post("/api/incidents", status_code=201)
def create(issue: Issue):
    return gsc.engine.submit(issue.model_dump())


@api.post("/api/incidents/{id_}/approve")
def approve(id_: str, p: Person):
    return gsc.engine.approve(id_, p.who, p.role)


@api.post("/api/incidents/{id_}/reject")
def reject(id_: str, p: Person):
    return gsc.engine.reject(id_, p.who, p.role, p.note)


@api.post("/api/incidents/{id_}/fixed-by-hand")
def fixed(id_: str, p: Person):
    return gsc.engine.manual_fix(id_, p.who, p.role, p.note)


@api.post("/api/runbooks/promote")
def promote(p: Promote):
    gsc.engine.promote(p.client, p.runbook, p.who)
    return {"ok": True}


@api.post("/api/kill-switch")
def kill_switch(s: Switch):
    return {"on": gsc.engine.kill_switch(s.on)}


@api.post("/api/demo/run/{id_}", status_code=201)
def run(id_: str):
    return gsc.run_scenario(id_)


@api.post("/api/demo/reset")
def reset():
    gsc.reset()
    return {"ok": True}


@api.post("/webhooks/alertmanager/{client}")
def alertmanager(client: str, body: dict, x_webhook_token: str = Header("")):
    """Prometheus Alertmanager. Each alert needs a 'service' label that is in the client pack."""
    secret = os.environ.get("GSC_WEBHOOK_TOKEN")
    if not secret or not hmac.compare_digest(secret.encode(), x_webhook_token.encode()):
        raise HTTPException(401, "Webhook token missing or wrong")
    made = [gsc.engine.submit({"client": client, "service": a["labels"].get("service", ""), "source": "Prometheus", "kind": "alert",
                               "title": a.get("annotations", {}).get("summary") or a["labels"].get("alertname", "Alert")})["id"]
            for a in body.get("alerts", []) if a.get("status") == "firing"]
    return {"incidents": made}
