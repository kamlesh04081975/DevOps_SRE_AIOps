"""Adapters against small stub servers that follow the documented formats. Not a live test."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from integrations.holmesgpt import HolmesInvestigator
from integrations.jira import JiraTracker
from integrations.slack import SlackNotifier
from testing.conftest import bad_release


@pytest.fixture
def stub():
    calls, answers = [], {}

    class H(BaseHTTPRequestHandler):
        def _do(self):
            n = int(self.headers.get("Content-Length") or 0)
            calls.append((self.command, self.path, json.loads(self.rfile.read(n) or b"null")))
            code, body = answers.get((self.command, self.path), (200, {}))
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())
        do_GET = do_POST = _do

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}", calls, answers
    s.shutdown()


def test_jira_create_and_close(stub):
    url, calls, answers = stub
    answers[("POST", "/rest/api/3/issue")] = (201, {"key": "RET-7"})
    answers[("GET", "/rest/api/3/issue/RET-7/transitions")] = (200, {"transitions": [{"id": "31", "to": {"name": "Done"}}]})
    j = JiraTracker(url, "a@example.com", "t")
    assert j.create("RET", "Title", change=True) == "RET-7"
    j.close("RET-7")
    assert calls[0][2]["fields"]["project"] == {"key": "RET"} and calls[-1][2] == {"transition": {"id": "31"}}


def test_jira_comment_outage_does_not_raise(stub):
    url, _, answers = stub
    answers[("POST", "/rest/api/3/issue/RET-7/comment")] = (500, {})
    JiraTracker(url, "a@example.com", "t").comment("RET-7", "hello")


def test_slack_escapes_text(stub):
    url, calls, _ = stub
    SlackNotifier(url + "/hook").send("<!channel> hi")
    assert calls[0][2] == {"text": "&lt;!channel&gt; hi"}


def test_holmes_answer_drives_the_level(app, stub):
    url, _, answers = stub
    good = {"cause": "bad_release", "confidence": 0.9, "summary": "New release is faulty", "evidence": ["500s after release"], "feature": None}
    answers[("POST", "/api/chat")] = (200, {"analysis": json.dumps(good)})
    app.engine.investigator = HolmesInvestigator(url)
    assert bad_release(app)["outcome"] == "auto_fixed"


@pytest.mark.parametrize("answer", ["not json", json.dumps({"cause": "delete_everything", "confidence": 1, "summary": "", "evidence": [], "feature": None})])
def test_bad_holmes_answer_goes_to_a_person(app, stub, answer):
    url, _, answers = stub
    answers[("POST", "/api/chat")] = (200, {"analysis": answer})
    app.engine.investigator = HolmesInvestigator(url)
    assert bad_release(app)["level"] == 3
