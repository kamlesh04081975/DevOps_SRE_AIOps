"""Decides the support level. Uses OPA when OPA_URL is set, else the same rules in Python."""
import time

import httpx
import yaml

REASONS = {
    "shared_change": "Changes a component shared between clients",
    "many_clients": "More than one client is affected",
    "planned_change": "Changes business rules, data, security design or architecture",
    "no_known_fix": "No matching past fix in this client's knowledge base",
    "no_approved_runbook": "No approved runbook for this cause",
    "low_confidence": "Not confident enough about the cause",
    "sensitive_category": "Touches a database, access, network, security or deletion",
    "not_reversible": "The fix cannot easily be undone",
    "runbook_needs_approval": "This runbook still needs approval",
    "client_requires_approval": "This client approves every fix",
    "suspicious_content": "Suspicious instructions were found in the logs and ignored",
    "kill_switch_on": "The kill switch is on",
    "proven_low_risk": "Proven fix, low risk, easy to undo",
    "policy_unavailable": "The policy service did not answer, so nothing may run",
}


class PolicyEngine:
    def __init__(self, limits_file, opa_url=None):
        self.limits = yaml.safe_load(open(limits_file, encoding="utf-8"))["limits"]
        self.opa_url = opa_url

    def decide(self, facts):
        if not self.opa_url:
            return self.rules(facts)
        try:
            r = self._ask(facts)
            r.raise_for_status()
            d = r.json()["result"]
            if d["level"] not in (1, 2, 3, 4, 5):
                raise ValueError("bad level")
            return {"level": d["level"], "reasons": sorted(d["reasons"])}
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return {"level": 3, "reasons": ["policy_unavailable"]}  # fail safe: a person decides

    def _ask(self, facts, tries=3):
        for n in range(tries):  # OPA may still be starting
            try:
                return httpx.post(f"{self.opa_url}/v1/data/gsaralcloud/level/decision", json={"input": facts}, timeout=5)
            except httpx.ConnectError:
                if n == tries - 1:
                    raise
                time.sleep(0.5)

    def status(self):
        if not self.opa_url:
            return "built-in rules"
        try:
            return "OPA" if httpx.get(f"{self.opa_url}/health", timeout=3).status_code == 200 else "OPA is not ready"
        except httpx.HTTPError:
            return "OPA is not reachable"

    def rules(self, f):
        lim = self.limits
        checks = {
            5: {"shared_change": f["change_type"] == "shared", "many_clients": f["affected_clients"] > 1},
            4: {"planned_change": f["change_type"] in lim["planned_change_types"]},
            3: {"no_known_fix": not f["known"], "no_approved_runbook": not f["has_runbook"],
                "low_confidence": f["confidence"] < lim["min_confidence"]},
            2: {"sensitive_category": f["category"] in lim["never_auto_categories"],
                "not_reversible": not f["reversible"], "runbook_needs_approval": f["runbook_level"] > 1,
                "client_requires_approval": not f["client_auto_fix"], "suspicious_content": f["content_flagged"],
                "kill_switch_on": f["kill_switch"]},
        }
        for level, rules in checks.items():
            hit = sorted(k for k, v in rules.items() if v)
            if hit:
                return {"level": level, "reasons": hit}
        return {"level": 1, "reasons": ["proven_low_risk"]}
