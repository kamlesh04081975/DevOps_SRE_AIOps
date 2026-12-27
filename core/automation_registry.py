"""Runbooks and their track record for each client."""
from pathlib import Path

import yaml


class Registry:
    def __init__(self, store, root: Path, limits):
        self.store, self.limits = store, limits
        self.shared = {r["id"]: r for r in (yaml.safe_load(f.read_text(encoding="utf-8")) for f in sorted(root.glob("*.yaml")))}

    def for_client(self, client):
        books = [r for r in self.shared.values() if r["status"] == "approved"]
        books += self.store.all("runbook", client)
        return [{**b, **self.record_of(client, b["id"], b["level"])} for b in books]

    def record_of(self, client, id_, level):
        return self.store.get("track", f"{client}/{id_}") or {"level": level, "streak": 0, "runs": 0, "failures": 0}

    def find(self, client, cause, feature=None):
        for b in self.for_client(client):
            h = b["handles"]
            if h["cause"] == cause and h.get("feature") == feature:
                return b
        return None

    def get(self, client, id_):
        return next((b for b in self.for_client(client) if b["id"] == id_), None)

    def record_run(self, client, id_, ok):
        with self.store.lock:
            self._record_run(client, id_, ok)

    def _record_run(self, client, id_, ok):
        b = self.get(client, id_)
        t = {k: b[k] for k in ("level", "streak", "runs", "failures")}
        t["runs"] += 1
        if ok:
            t["streak"] += 1
        else:  # one failed verification sends the runbook back to level 2
            t.update(streak=0, failures=t["failures"] + 1, level=2)
        self.store.put("track", f"{client}/{id_}", t, client)

    def promotable(self, client, book, auto_fix):
        return (book["level"] == 2 and book["streak"] >= self.limits["promotion_runs"] and book["reversible"]
                and book["category"] not in self.limits["never_auto_categories"] and auto_fix)

    def promote(self, client, id_, auto_fix):
        b = self.get(client, id_)
        if not b or not self.promotable(client, b, auto_fix):
            raise ValueError("This runbook has not earned level 1")
        self.store.put("track", f"{client}/{id_}",
                       {"level": 1, "streak": b["streak"], "runs": b["runs"], "failures": b["failures"]}, client)

    def learn_feature_switch(self, client, feature):
        t = self.shared["disable-feature"]
        b = {**t, "id": f"disable-feature-{feature}", "title": f"Switch off the {feature} feature", "status": "approved",
             "handles": {"cause": "code_defect", "feature": feature},
             "action": {"type": "disable_feature", "params": {"feature": feature}}}
        self.store.put("runbook", f"{client}/{b['id']}", b, client)
        return b
