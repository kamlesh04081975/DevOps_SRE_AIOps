"""Puts the parts together. Settings come from environment variables."""
import os
from pathlib import Path

import yaml

from agents.investigator import RuleInvestigator
from core.automation_registry import Registry
from core.clock import DemoClock
from core.execution_engine import Signer
from core.incident_engine import STAGES, LEVELS, Engine
from core.knowledge_base import KnowledgeBase
from core.policy_engine import PolicyEngine
from core.reporting import summary
from core.store import Store
from core.tenants import Tenants
from integrations.simulator import ESHopSimulator
from integrations.tracker import LocalNotifier, LocalTracker

ROOT = Path(__file__).resolve().parent.parent


class App:
    def __init__(self, db=":memory:", clock=None, opa_url=None, use_env=False):
        self.tenants, self.store = Tenants(ROOT / "clients"), Store(db)
        last = max([i["updated"] for i in self.store.all("incident")], default=0)
        self.clock = clock or DemoClock(float(os.environ.get("GSC_CLOCK_SCALE", 60)), float(os.environ.get("GSC_STAGE_SECONDS", 1)), last)
        self.policy = PolicyEngine(ROOT / "policies/limits.yaml", opa_url or (os.environ.get("OPA_URL") if use_env else None))
        self.scenarios = yaml.safe_load((ROOT / "testing/scenarios/scenarios.yaml").read_text(encoding="utf-8"))
        self.use_env = use_env
        self._build()

    def _build(self):
        s, env = self.store, os.environ if self.use_env else {}
        self.kb = KnowledgeBase(s, self.tenants)
        self.registry = Registry(s, ROOT / "runbooks", self.policy.limits)
        self.env = ESHopSimulator(s, self.clock, self.tenants)
        investigator, tracker, notifier = RuleInvestigator(), LocalTracker(s), LocalNotifier()
        if env.get("HOLMES_URL"):
            from integrations.holmesgpt import HolmesInvestigator
            investigator = HolmesInvestigator(env["HOLMES_URL"], env.get("HOLMES_API_KEY"))
        if env.get("JIRA_URL"):
            from integrations.jira import JiraTracker
            tracker = JiraTracker(env["JIRA_URL"], env["JIRA_EMAIL"], env["JIRA_API_TOKEN"])
        if env.get("SLACK_WEBHOOK_URL"):
            from integrations.slack import SlackNotifier
            notifier = SlackNotifier(env["SLACK_WEBHOOK_URL"])
        self.engine = Engine(s, self.clock, self.tenants, self.kb, self.registry, self.policy, self.env, investigator, tracker, notifier, Signer())
        self.simulated = {"eShop": True, "Jira": tracker.simulated, "Slack": notifier.simulated,
                          "AI investigation (fixed rules are used)": isinstance(investigator, RuleInvestigator)}

    def reset(self):
        with self.engine.lock:
            background, self.engine.retired = self.engine.background, True
            self.store.clear()
            self._build()
            self.engine.background = background

    def run_scenario(self, id_):
        s = next((x for x in self.scenarios if x["id"] == id_), None)
        if not s:
            raise KeyError(f"Unknown scenario {id_}")
        if s.get("fault"):
            self.env.inject(s["client"], s["fault"])
        return self.engine.submit({"client": s["client"], **s["issue"]})

    def state(self):
        inc = self.store.all("incident")
        return {
            "now": self.clock.now(), "stages": STAGES, "levels": LEVELS, "kill_switch": self.engine.kill_switch(),
            "simulated": [k for k, v in self.simulated.items() if v],
            "clients": [{"id": c, "name": p["name"]} for c, p in self.tenants.packs.items()],
            "summary": {c or "all": summary(inc, self.tenants, self.env, self.clock.now(), c) for c in (None, *self.tenants.packs)},
            "incidents": inc[::-1],
            "runbooks": [{"client": c, **{k: b[k] for k in ("id", "title", "level", "streak", "runs", "failures")},
                          "promotable": self.registry.promotable(c, b, p["auto_fix"])}
                         for c, p in self.tenants.packs.items() for b in self.registry.for_client(c)],
            "scenarios": [{k: s[k] for k in ("id", "title", "client")} for s in self.scenarios],
        }
