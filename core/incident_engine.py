"""The workflow. Every issue enters the same eight stages; the level decides where it stops.

State is saved after every change. This small engine is enough for the demo;
Temporal should replace it before a client pilot (see docs/roadmap.md).
"""
import threading

from agents import fix_planner, verifier
from core.execution_engine import ActionRefused, Runner
from core.policy_engine import REASONS
from core.redaction import clean, screen

STAGES = ["Detect", "Triage", "Diagnose", "Decide", "Approve", "Fix", "Verify", "Learn"]
DETECT, TRIAGE, DIAGNOSE, DECIDE, APPROVE, FIX, VERIFY, LEARN = range(8)
LEVELS = {1: "Auto-fix", 2: "Approve and fix", 3: "Investigate", 4: "Planned change", 5: "Multi-client change"}
OPEN = ("running", "waiting", "red_flag", "scheduled")
KINDS = ("alert", "bug", "change_request", "finding")


class NotAllowed(Exception):
    pass


class Engine:
    def __init__(self, store, clock, tenants, kb, registry, policy, env, investigator, tracker, notifier, signer):
        self.store, self.clock, self.tenants, self.kb, self.registry = store, clock, tenants, kb, registry
        self.policy, self.env, self.investigator = policy, env, investigator
        self.tracker, self.notifier, self.signer = tracker, notifier, signer
        self.runners = {c: Runner(p, signer, env, clock) for c, p in tenants.packs.items()}
        self.lock = threading.RLock()
        self.background, self.retired = False, False

    # ---------------------------------------------------------------- helpers
    def _save(self, inc):
        with self.lock:
            if self.retired:  # the demo was reset while this issue was running
                return
            inc["updated"] = self.clock.now()
            self.store.put("incident", inc["id"], inc, inc["client"])

    def _mark(self, inc, i, status, summary):
        s, now = inc["stages"][i], self.clock.now()
        s["started"] = s["started"] or now
        s["ended"] = now if status in ("done", "skipped", "failed") else None
        s.update(status=status, summary=summary)

    def _log(self, inc, who, text):
        inc["log"].append({"at": self.clock.now(), "who": who, "text": text})

    def _tell(self, inc, text):
        self._log(inc, "Workflow", text)
        self.tracker.comment(inc["ticket"], text)

    def _stop(self, inc, state, waiting_for, ask):
        inc.update(state=state, waiting_for=waiting_for, ask=ask)
        self.notifier.send(f"{inc['ticket']} {inc['title']}: {ask}")

    def kill_switch(self, on=None):
        if on is not None:
            self.store.put("setting", "kill_switch", bool(on))
        return bool(self.store.get("setting", "kill_switch"))

    # ---------------------------------------------------------------- intake
    def submit(self, issue):
        pack = self.tenants.get(issue["client"])
        if issue["kind"] not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        if issue["service"] not in pack["services"]:
            raise ValueError(f"{issue['service']} is not in the {pack['name']} client pack")
        with self.lock:
            n = self.store.next_number("incident")
            inc = {
                "id": f"INC-{n:04d}", "client": pack["id"], "client_name": pack["name"],
                "title": clean(str(issue["title"]))[:160], "source": str(issue["source"])[:40], "kind": issue["kind"],
                "service": issue["service"], "component": issue.get("component"),
                "ticket": issue.get("ticket") or self.tracker.create(pack["jira_project"], clean(str(issue["title"]))[:160]),
                "created": self.clock.now(), "updated": self.clock.now(), "closed": None,
                "state": "running", "stage": DETECT, "level": None, "priority": None, "outcome": None,
                "waiting_for": [], "ask": None, "approvals": [], "human_steps": 0, "had_failure": False,
                "evidence": [], "quarantined": 0, "diagnosis": None, "match": None, "runbook": None, "reasons": [],
                "patch": None, "change_ticket": None, "affected": [pack["id"]], "fix_started": False, "result": None,
                "lesson": None, "log": [],
                "stages": [{"name": s, "status": "not_reached", "summary": "", "started": None, "ended": None} for s in STAGES],
            }
            self._save(inc)
        self._go(inc["id"])
        return self.store.get("incident", inc["id"])

    def _go(self, id_):
        if self.background:
            threading.Thread(target=self.process, args=(id_,), daemon=True).start()
        else:
            self.process(id_)

    def resume(self):
        """After a restart, continue incidents that were running."""
        for inc in self.store.all("incident"):
            if inc["state"] == "running":
                self._go(inc["id"])

    # ---------------------------------------------------------------- the loop
    def process(self, id_):
        steps = [self._detect, self._triage, self._diagnose, self._decide, self._approve, self._fix, self._verify, self._learn]
        while True:
            with self.lock:
                inc = self.store.get("incident", id_)
                if not inc or inc["state"] != "running":
                    return
                self._mark(inc, inc["stage"], "running", "Working")
                self._save(inc)
            self.clock.stage_pause()
            # No lock here: a slow AI or Jira call must not hold up other issues. While an issue is
            # "running" only this thread may change it; people can act only once it has stopped.
            try:
                steps[inc["stage"]](inc)
            except Exception as e:  # any surprise stops safely with a person
                inc["had_failure"] = True
                self._mark(inc, inc["stage"], "failed", f"Stopped safely: {type(e).__name__}")
                self._log(inc, "Workflow", f"Error in {STAGES[inc['stage']]}: {clean(str(e))[:200]}")
                self._stop(inc, "red_flag", ["on_call_engineer"], "The workflow hit an error. Please take over")
            self._save(inc)

    def _next(self, inc, i, summary):
        self._mark(inc, i, "done", summary)
        inc["stage"] = i + 1

    def _close(self, inc, outcome, text):
        inc.update(state="closed", outcome=outcome, closed=self.clock.now(), waiting_for=[], ask=None)
        self._tell(inc, text)
        self.tracker.close(inc["ticket"])

    # ---------------------------------------------------------------- stages
    def _detect(self, inc):
        self._tell(inc, f"{inc['source']} raised this issue. Ticket {inc['ticket']} is linked.")
        self._next(inc, DETECT, f"Received from {inc['source']}, ticket {inc['ticket']}")

    def _triage(self, inc):
        slo, seen = self.tenants.get(inc["client"])["slo"], self.env.observe(inc["client"], inc["service"])
        ok = verifier.healthy(seen, slo)
        for other in self.store.all("incident", inc["client"]):
            if (other["id"] != inc["id"] and other["state"] in OPEN and int(other["id"][4:]) < int(inc["id"][4:])
                    and (other["service"], other["kind"], other["title"]) == (inc["service"], inc["kind"], inc["title"])):
                return self._end_early(inc, "duplicate", f"Same as {other['ticket']}, which is still open")
        if inc["kind"] == "alert" and ok:
            return self._end_early(inc, "false_alarm", "The service is healthy. " + verifier.describe(seen, slo))
        tier = self.tenants.get(inc["client"])["services"][inc["service"]]["tier"]
        if inc["kind"] == "change_request":
            inc["priority"] = "P4"
        elif inc["kind"] == "finding":
            inc["priority"] = "P2"
        else:
            inc["priority"] = "P1" if tier == 1 and seen["error_rate"] >= 0.1 else "P2" if tier == 1 and not ok else "P3"
        self._next(inc, TRIAGE, f"{inc['priority']}, real issue in {inc['service']}")

    def _end_early(self, inc, outcome, why):
        self._mark(inc, TRIAGE, "done", why)
        for i in range(DIAGNOSE, LEARN):
            self._mark(inc, i, "skipped", "Not needed")
        self._mark(inc, LEARN, "done", "Recorded, no change made")
        inc["stage"] = LEARN
        self._close(inc, outcome, f"Closed without action. {why}.")

    def _diagnose(self, inc):
        slo, seen = self.tenants.get(inc["client"])["slo"], self.env.observe(inc["client"], inc["service"])
        seen["logs"], inc["quarantined"] = screen(seen["logs"])
        seen["healthy"] = verifier.healthy(seen, slo)
        d = self.investigator.diagnose({k: inc[k] for k in ("kind", "title", "source", "service", "component")}, seen)
        inc["evidence"] = d["evidence"]
        # RAG finds similar cases; live evidence must point to the same cause before it counts as known.
        hits = self.kb.search(inc["client"], " ".join([inc["title"], d["summary"], *d["evidence"]]))
        hit = next((h for h in hits if h["score"] >= 0.12 and h["cause_code"] == d["cause"] and h.get("feature") == d["feature"]), None)
        if hit:
            inc["match"] = {k: hit.get(k) for k in ("id", "symptom", "cause", "fix", "proof", "score")}
            d["confidence"] = round(min(0.97, d["confidence"] + 0.15), 2)
        inc["diagnosis"] = d
        if d["change_type"] == "shared" and inc["component"]:
            inc["affected"] = self.tenants.using_component(inc["component"])
        if inc["quarantined"]:
            self._log(inc, "Workflow", f"Ignored {inc['quarantined']} log line that tried to give instructions.")
        self._next(inc, DIAGNOSE, d["summary"] + (f" Seen before: {hit['id']}." if hit else " No past fix found."))

    def _decide(self, inc):
        pack, d = self.tenants.get(inc["client"]), inc["diagnosis"]
        book = self.registry.find(inc["client"], d["cause"], d["feature"])
        facts = {
            "change_type": d["change_type"], "affected_clients": len(inc["affected"]), "known": bool(inc["match"]),
            "has_runbook": bool(book), "confidence": d["confidence"], "category": book["category"] if book else "",
            "reversible": bool(book and book["reversible"]), "runbook_level": book["level"] if book else 3,
            "client_auto_fix": pack["auto_fix"], "content_flagged": inc["quarantined"] > 0, "kill_switch": self.kill_switch(),
        }
        got = self.policy.decide(facts)
        inc["level"], inc["reasons"] = got["level"], [REASONS[r] for r in got["reasons"]]
        if inc["level"] <= 2:
            inc["runbook"] = {"id": book["id"], "title": book["title"], "action": fix_planner.plan_action(book, inc["service"])}
        elif inc["level"] == 3:
            inc["patch"] = fix_planner.draft_patch(d, inc["service"])
        else:
            inc["change_ticket"] = self.tracker.create(pack["jira_project"], f"Change: {inc['title']}", change=True)
            if inc["level"] == 5:
                self.env.pause_rollouts(inc["affected"])
                self._log(inc, "Workflow", "Paused releases for " + ", ".join(self.tenants.get(c)["name"] for c in inc["affected"]) + ".")
        self._next(inc, DECIDE, f"Level {inc['level']}, {LEVELS[inc['level']]}: {inc['reasons'][0]}")

    def _roles(self, inc):
        a = self.tenants.get(inc["client"])["approvers"][inc["level"]]
        return ("all", a["all_of"]) if "all_of" in a else ("any", a["any_of"])

    def _approve(self, inc):
        if inc["level"] == 1:
            return self._next(inc, APPROVE, "Approved by policy")
        _, roles = self._roles(inc)
        if inc["level"] == 2:
            self._mark(inc, APPROVE, "waiting", "Waiting for one approval")
            return self._stop(inc, "waiting", roles, f"Approve: {inc['runbook']['title']}")
        if inc["level"] == 3:
            ask = "Review the draft patch" if inc["patch"] else "Find the cause and fix it by hand"
        else:
            ask = f"Agree change {inc['change_ticket']}"
        self._mark(inc, APPROVE, "red_flag", "Red flag: " + ask[0].lower() + ask[1:])
        self._stop(inc, "red_flag", roles, ask)

    def _fix(self, inc):
        if inc["fix_started"]:
            inc["had_failure"] = True
            self._mark(inc, FIX, "failed", "Interrupted during the fix. It was not repeated")
            return self._stop(inc, "red_flag", ["on_call_engineer"], "Check whether the fix was applied")
        if self.kill_switch():
            self._mark(inc, FIX, "red_flag", "Red flag: the kill switch is on")
            return self._stop(inc, "red_flag", ["on_call_engineer"], "The kill switch is on. Fix by hand")
        inc["fix_started"] = True
        self._save(inc)
        if inc["patch"]:
            inc["result"] = self.env.deploy_patch(inc["client"], inc["patch"])
        else:
            order = self.signer.sign(inc["client"], inc["id"], inc["runbook"]["action"], self.clock.now())
            try:
                inc["result"] = self.runners[inc["client"]].run(order)
            except ActionRefused as e:
                inc["had_failure"] = True
                self._mark(inc, FIX, "failed", f"The client's runner refused: {e}")
                return self._stop(inc, "red_flag", ["on_call_engineer"], "The action was refused. Please take over")
        self._tell(inc, inc["result"]["done"] + ".")
        self._next(inc, FIX, inc["result"]["done"])

    def _verify(self, inc):
        slo, seen = self.tenants.get(inc["client"])["slo"], self.env.observe(inc["client"], inc["service"])
        if verifier.healthy(seen, slo):
            if inc["runbook"]:
                self.registry.record_run(inc["client"], inc["runbook"]["id"], True)
            return self._next(inc, VERIFY, "Within SLO. " + verifier.describe(seen, slo))
        inc["had_failure"], undone = True, ""
        if inc["result"] and inc["result"].get("undo"):
            self.env.undo(inc["result"]["undo"])
            undone = " The change was undone."
        if inc["runbook"]:
            self.registry.record_run(inc["client"], inc["runbook"]["id"], False)
        self._mark(inc, VERIFY, "failed", "Still outside the SLO." + undone)
        self._tell(inc, "The fix did not work." + undone + " A person is needed.")
        self._stop(inc, "red_flag", ["on_call_engineer"], "The fix did not work. Please take over")

    def _learn(self, inc):
        if inc["level"] and inc["level"] <= 2 and inc["match"] and not inc["had_failure"]:
            b = self.registry.get(inc["client"], inc["runbook"]["id"])
            self._mark(inc, LEARN, "done", f"{b['title']}: {b['streak']} clean run{'s' if b['streak'] != 1 else ''} in a row")
            self._recurrence(inc)
            return self._close(inc, "auto_fixed" if inc["level"] == 1 else "approved_fixed", "Fixed and verified. Ticket closed.")
        d = inc["diagnosis"]
        by_hand = next((a for a in reversed(inc["approvals"]) if a["what"] == "Fixed by hand"), None)
        inc["lesson"] = {
            "symptom": inc["title"], "cause": by_hand["note"] if by_hand and d["cause"] == "unknown" else d["summary"],
            "fix": by_hand["note"] if by_hand else inc["result"]["done"], "proof": inc["stages"][VERIFY]["summary"],
            "runbook": f"Switch off the {d['feature']} feature" if inc["patch"] else None,
        }
        self._mark(inc, LEARN, "waiting", "Waiting for a person to approve the lesson")
        self._stop(inc, "waiting", ["lead_engineer"], "Approve the lesson for the knowledge base")

    def _recurrence(self, inc):
        since = self.clock.now() - 30 * 86400
        same = [i for i in self.store.all("incident", inc["client"]) if i["created"] >= since and i["id"] != inc["id"]
                and i["outcome"] == "auto_fixed" and i["runbook"]["id"] == inc["runbook"]["id"] and i["service"] == inc["service"]]
        n = len(same) + 1
        if inc["level"] == 1 and n == self.policy.limits["recurrence_limit"]:
            key = self.tracker.create(self.tenants.get(inc["client"])["jira_project"], f"Problem: {inc['title']} keeps returning")
            self._tell(inc, f"Auto-fixed {n} times in 30 days. Opened problem ticket {key} for a permanent fix.")

    # ---------------------------------------------------------------- people
    def _person(self, inc, who, role, what, note=""):
        if not who.strip():
            raise NotAllowed("A name is required")
        if role not in inc["waiting_for"]:
            raise NotAllowed(f"{role} cannot do this. It needs: {', '.join(inc['waiting_for']) or 'nobody'}")
        inc["human_steps"] += 1
        inc["approvals"].append({"who": who.strip()[:60], "role": role, "what": what, "note": clean(note)[:400], "at": self.clock.now()})
        self._log(inc, f"{who.strip()[:60]} ({role.replace('_', ' ')})", what + (f": {clean(note)[:400]}" if note else ""))

    def _load(self, id_):
        inc = self.store.get("incident", id_)
        if not inc:
            raise KeyError(f"Unknown incident {id_}")
        return inc

    def approve(self, id_, who, role):
        """Approve a runbook, a patch, a planned change or a lesson, whichever the incident waits for."""
        with self.lock:
            inc = self._load(id_)
            if inc["state"] not in ("waiting", "red_flag") or inc["stages"][inc["stage"]]["status"] == "failed":
                raise NotAllowed("This issue is not waiting for an approval")
            if inc["stage"] == LEARN:
                self._person(inc, who, role, "Approved the lesson")
                self._keep_lesson(inc)
                self._save(inc)
                return inc
            if inc["stage"] != APPROVE or (inc["level"] == 3 and not inc["patch"]):
                raise NotAllowed("There is nothing to approve. This needs a fix by hand")
            what = {2: "Approved the fix", 3: "Approved the patch"}.get(inc["level"], f"Agreed change {inc['change_ticket']}")
            self._person(inc, who, role, what)
            mode, _ = self._roles(inc)
            if mode == "all":
                inc["waiting_for"] = [r for r in inc["waiting_for"] if r != role]
                if inc["waiting_for"]:
                    inc["stages"][APPROVE]["summary"] = "Red flag: still needs " + ", ".join(r.replace("_", " ") for r in inc["waiting_for"])
                    self._save(inc)
                    return inc
                self._next(inc, APPROVE, "Agreed by everyone")
                self._mark(inc, FIX, "waiting", "Planned change. The project team delivers it")
                self._stop(inc, "scheduled", ["change_owner"], f"Deliver change {inc['change_ticket']}")
                self._save(inc)
                return inc
            self._next(inc, APPROVE, f"Approved by {who.strip()[:60]}")
            inc.update(state="running", waiting_for=[], ask=None)
            self._save(inc)
        self._go(id_)
        return self._load(id_)

    def reject(self, id_, who, role, note):
        with self.lock:
            inc = self._load(id_)
            if inc["state"] not in ("waiting", "red_flag") or inc["stage"] not in (APPROVE, LEARN):
                raise NotAllowed("This issue is not waiting for an approval")
            self._person(inc, who, role, "Rejected", note)
            if inc["stage"] == LEARN:
                self._mark(inc, LEARN, "done", "Lesson rejected. Nothing was added to the knowledge base")
                self._close(inc, self._human_outcome(inc), "Fixed. The lesson was not kept.")
            elif inc["level"] >= 4:
                self._mark(inc, APPROVE, "done", "The change was not agreed")
                self._close(inc, "rejected", "The change was not agreed. Nothing was changed.")
            else:
                self._mark(inc, APPROVE, "red_flag", "Red flag: rejected, fix by hand")
                inc["patch"] = inc["runbook"] = None
                self._stop(inc, "red_flag", ["on_call_engineer"], "The proposal was rejected. Fix it by hand")
            self._save(inc)
            return inc

    def manual_fix(self, id_, who, role, note):
        """A person fixed it outside the workflow. The workflow still verifies and learns."""
        with self.lock:
            inc = self._load(id_)
            if inc["state"] not in ("red_flag", "scheduled") or (inc["level"] and inc["level"] >= 4 and inc["state"] != "scheduled"):
                raise NotAllowed("This issue is not waiting for a fix by hand")
            if not note.strip():
                raise NotAllowed("Describe what was fixed")
            if inc["state"] == "red_flag":
                inc["waiting_for"] = sorted({*inc["waiting_for"], "on_call_engineer", "lead_engineer"})
            self._person(inc, who, role, "Fixed by hand", note)
            self.env.manual_fix(inc["affected"], inc["service"])
            if inc["level"] == 5:
                self.env.pause_rollouts(inc["affected"], False)
            for i in range(inc["stage"], VERIFY):
                self._mark(inc, i, "done", "Done by a person")
            inc["runbook"] = inc["patch"] = None
            inc["result"] = {"done": clean(note)[:400], "undo": None}
            inc.update(state="running", stage=VERIFY, waiting_for=[], ask=None)
            self._save(inc)
        self._go(id_)
        return self._load(id_)

    def _human_outcome(self, inc):
        return "planned_change" if inc["level"] and inc["level"] >= 4 else "engineer_fixed"

    def _keep_lesson(self, inc):
        d, l = inc["diagnosis"], inc["lesson"]
        rec = {"id": f"kb-{inc['id'].lower()}", "symptom": l["symptom"] + ". " + " ".join(inc["evidence"][-1:]), "cause": l["cause"],
               "cause_code": d["cause"], "feature": d["feature"], "fix": l["fix"], "proof": l["proof"], "runbook": None}
        text = "Added to the knowledge base"
        if inc["patch"]:
            rec["runbook"] = self.registry.learn_feature_switch(inc["client"], d["feature"])["id"]
            text += ", with a new level 2 runbook"
        self.kb.add(inc["client"], rec)
        self._mark(inc, LEARN, "done", text)
        self._close(inc, self._human_outcome(inc), f"Fixed and verified. {text}.")

    def promote(self, client, runbook, who):
        if not who.strip():
            raise NotAllowed("A name is required")
        with self.lock:
            try:
                self.registry.promote(client, runbook, self.tenants.get(client)["auto_fix"])
            except ValueError as e:
                raise NotAllowed(str(e))
            self.store.put("audit", f"promote-{client}-{runbook}-{self.clock.now()}", {"who": who, "at": self.clock.now()}, client)
