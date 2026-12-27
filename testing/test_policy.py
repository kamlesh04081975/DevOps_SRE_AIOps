"""The Python rules and level.rego must agree on every combination of facts."""
import itertools
import json
import os
import shutil
import subprocess

import pytest

from core.app import ROOT
from core.policy_engine import PolicyEngine

BASE = dict(change_type="operational", affected_clients=1, known=True, has_runbook=True, confidence=0.9, category="release",
            reversible=True, runbook_level=1, client_auto_fix=True, content_flagged=False, kill_switch=False)
OPTIONS = dict(change_type=["operational", "code", "business", "shared"], affected_clients=[1, 3], known=[True, False],
               has_runbook=[True, False], confidence=[0.79, 0.8], category=["release", "database"], reversible=[True, False],
               runbook_level=[1, 2], client_auto_fix=[True, False], content_flagged=[False, True], kill_switch=[False, True])
P = PolicyEngine(ROOT / "policies/limits.yaml")
OPA = os.environ.get("OPA_BIN") or shutil.which("opa")


def test_only_the_clean_case_is_level1():
    cases = [dict(zip(OPTIONS, v)) for v in itertools.product(*OPTIONS.values())]
    ones = [c for c in cases if P.rules(c)["level"] == 1]
    assert ones == [{**BASE, "change_type": t, "confidence": 0.8} for t in ("operational", "code")]


def test_policy_service_down_means_a_person_decides():
    assert PolicyEngine(ROOT / "policies/limits.yaml", "http://127.0.0.1:9").decide(BASE)["level"] == 3


@pytest.mark.skipif(not OPA, reason="set OPA_BIN to compare with OPA")
def test_opa_gives_the_same_answers(tmp_path):
    cases = [dict(zip(OPTIONS, v)) for v in itertools.product(*OPTIONS.values())]
    (tmp_path / "in.json").write_text(json.dumps({"cases": cases}))
    q = "[d | some c in input.cases; d := data.gsaralcloud.level.decision with input as c]"
    r = subprocess.run([OPA, "eval", "-f", "json", "--import", "rego.v1", "-d", str(ROOT / "policies"), "-i", str(tmp_path / "in.json"), q],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    got = json.loads(r.stdout)["result"][0]["expressions"][0]["value"]
    assert len(got) == len(cases) == 4096
    for c, g in zip(cases, got):
        assert {"level": g["level"], "reasons": sorted(g["reasons"])} == P.rules(c), c
