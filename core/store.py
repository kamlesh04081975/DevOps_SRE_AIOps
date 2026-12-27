"""SQLite storage. Every stage change is saved, so a restart loses nothing."""
import json
import sqlite3
import threading


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.RLock()
        self.on_save = None  # optional callback, used by the demo recorder
        with self.lock:
            self.db.execute("CREATE TABLE IF NOT EXISTS docs(kind TEXT, id TEXT, client TEXT, body TEXT, "
                            "PRIMARY KEY(kind, id))")
            self.db.commit()

    def put(self, kind, id_, body, client=""):
        with self.lock:
            self.db.execute("INSERT INTO docs VALUES(?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET "
                            "body=excluded.body, client=excluded.client", (kind, id_, client, json.dumps(body)))
            self.db.commit()
        if self.on_save and kind == "incident":
            self.on_save(body)

    def get(self, kind, id_):
        with self.lock:
            row = self.db.execute("SELECT body FROM docs WHERE kind=? AND id=?", (kind, id_)).fetchone()
        return json.loads(row[0]) if row else None

    def all(self, kind, client=None):
        q, a = "SELECT body FROM docs WHERE kind=?", [kind]
        if client is not None:
            q, a = q + " AND client=?", a + [client]
        with self.lock:
            return [json.loads(r[0]) for r in self.db.execute(q + " ORDER BY rowid", a)]

    def next_number(self, name, start=1):
        with self.lock:
            n = (self.get("counter", name) or start - 1) + 1
            self.put("counter", name, n)
            return n

    def clear(self):
        with self.lock:
            self.db.execute("DELETE FROM docs")
            self.db.commit()
