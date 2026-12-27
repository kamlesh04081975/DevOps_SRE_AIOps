"""Runs the whole demo with a controlled clock and writes a dashboard replay as one HTML file.

Usage: python -m testing.record_demo [output.html]
"""
import json
import sys

from core.app import ROOT, App
from core.clock import ManualClock

STEPS = [
    ("Bad release", "Level 1. The workflow matches a past case, rolls back and checks the SLO. No human needed.", "run", "bad-release"),
    ("Database connections run out", "Level 2. The fix is known, but it touches the database, so it stops for one approval.", "run", "db-pool"),
    ("The service owner approves", "One click. The workflow applies the fix, verifies it and closes the ticket.", "ok", "db-pool", "Meera", "service_owner"),
    ("Unknown exception in ordering", "Level 3. No past fix exists, so a red flag appears with evidence and a draft patch.", "run", "unknown-exception"),
    ("The lead engineer approves the patch", "The patch is released and verified. The lesson waits for approval.", "ok", "unknown-exception", "Arjun", "lead_engineer"),
    ("The lesson is approved", "The knowledge base gains the case and a new level 2 runbook.", "ok", "unknown-exception", "Arjun", "lead_engineer"),
    ("A similar fault arrives", "Now level 2, not level 3. An investigation has become one click.", "run", "similar-exception"),
    ("The on-call engineer approves", "The faulty feature is switched off and the service recovers.", "ok", "similar-exception", "Meera", "on_call_engineer"),
    ("Same bad release, stricter client", "This client approves every fix, so the same issue is level 2 here.", "run", "strict-client"),
    ("New order cancellation rule", "Level 4. This is a business decision, so it raises a red flag and a change ticket.", "run", "business-change"),
    ("Security flaw in a shared library", "Level 5. All three clients are affected and their releases are paused.", "run", "shared-flaw"),
    ("False alarm", "The service is healthy, so it closes at triage and nothing is changed.", "run", "false-alarm"),
    ("Malicious text in a log", "The instruction is ignored and a person is asked to check.", "run", "malicious-log"),
    ("A fix that does not work", "Verification fails, the change is undone and a person is called.", "run", "fix-fails"),
]


def record():
    app = App(clock=ManualClock(start=1_798_000_000))
    empty, base = app.state(), app.state()
    base = {k: base[k] for k in ("stages", "levels", "clients", "simulated", "kill_switch")}
    out, last, ids, frames = [], {}, {}, []

    def on_save(inc):
        if inc["state"] == "running" and inc["stages"][inc["stage"]]["status"] == "running":
            return
        inc = json.loads(json.dumps(inc))
        old = last.get(inc["id"], {})
        frames.append({"inc": {"id": inc["id"], **{k: v for k, v in inc.items() if old.get(k) != v}}})
        last[inc["id"]] = inc

    app.store.on_save = on_save
    for title, note, kind, sid, *person in STEPS:
        frames.clear()
        if kind == "run":
            ids[sid] = app.run_scenario(sid)["id"]
        else:
            app.clock.advance(6)
            app.engine.approve(ids[sid], *person)
        st = app.state()
        frames[-1]["summary"] = st["summary"]
        out.append({"title": title, "note": note, "frames": list(frames), "books": st["runbooks"]})
    return {"base": base, "empty": empty["summary"], "books0": empty["runbooks"], "steps": out}


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "demo-replay.html"
    page = (ROOT / "portal/static/index.html").read_text(encoding="utf-8")
    blob = json.dumps(record(), separators=(",", ":")).replace("<", "\\u003c")
    page = page.replace("<script>\n{", f"<script>window.RECORDING={blob}</script>\n<script>\n{{", 1)
    open(target, "w", encoding="utf-8").write(page)
    print(f"Wrote {target} ({len(page) // 1024} KB)")
