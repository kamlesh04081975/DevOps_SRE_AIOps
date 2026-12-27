"""Jira Cloud (REST API v3). Tested against a stub, not against a live site."""
import logging

import httpx

log = logging.getLogger("gsc.jira")


class JiraTracker:
    simulated = False

    def __init__(self, url, email, token, issue_type="Task", done="Done"):
        self.http = httpx.Client(base_url=url.rstrip("/"), auth=(email, token), timeout=15)
        self.issue_type, self.done = issue_type, done

    @staticmethod
    def _doc(text):
        return {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [{"type": "text", "text": text or " "}]}]}

    def create(self, project, title, description="", change=False):
        r = self.http.post("/rest/api/3/issue", json={"fields": {
            "project": {"key": project}, "summary": title[:250], "description": self._doc(description),
            "issuetype": {"name": self.issue_type}, "labels": ["gsaralcloud"] + (["change"] if change else [])}})
        r.raise_for_status()
        return r.json()["key"]

    def comment(self, key, text):
        try:  # a Jira outage must not stop a fix that is under way
            self.http.post(f"/rest/api/3/issue/{key}/comment", json={"body": self._doc(text)}).raise_for_status()
        except httpx.HTTPError as e:
            log.warning("Jira comment on %s failed: %s", key, e)

    def close(self, key):
        try:
            r = self.http.get(f"/rest/api/3/issue/{key}/transitions")
            r.raise_for_status()
            t = next(t for t in r.json()["transitions"] if t["to"]["name"] == self.done)
            self.http.post(f"/rest/api/3/issue/{key}/transitions", json={"transition": {"id": t["id"]}}).raise_for_status()
        except (httpx.HTTPError, StopIteration, KeyError) as e:
            log.warning("Jira could not close %s: %r", key, e)
