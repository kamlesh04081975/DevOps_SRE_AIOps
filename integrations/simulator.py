"""A simulated eShop for each client. A fault clears only when the right action is taken."""
import threading


class ESHopSimulator:
    def __init__(self, store, clock, tenants):
        self.store, self.clock, self.tenants, self.lock = store, clock, tenants, threading.RLock()
        self.w = store.get("world", "eshop") or {"faults": [], "releases": {}, "pools": {}, "features_off": {}, "paused": []}

    def _save(self):
        self.store.put("world", "eshop", self.w)

    def _key(self, client, service):
        return f"{client}/{service}"

    # --- demo control -------------------------------------------------
    def inject(self, client, spec):
        with self.lock:
            f = {**spec, "client": client, "start": self.clock.now(), "end": None}
            k = self._key(client, spec.get("service", ""))
            if f["type"] == "bad_release":
                old = self.w["releases"].get(k, "1.4.0")
                a, b, _ = old.split(".")
                f.update(error_rate=0.18, previous=old, version=f"{a}.{int(b) + 1}.0")
                self.w["releases"][k] = f["version"]
            elif f["type"] == "db_pool_exhausted":
                self.w["pools"][k] = 100
                f["error_rate"] = 0.30
            elif f["type"] == "code_defect":
                off = self.w["features_off"].setdefault(k, [])
                if f["feature"] in off:  # the demo switches the feature on again first
                    off.remove(f["feature"])
                f["error_rate"] = 0.05
            else:
                f["error_rate"] = 0.0
            self.w["faults"].append(f)
            self._save()

    # --- read ----------------------------------------------------------
    def _active(self, client, service=None):
        return [f for f in self.w["faults"] if f["client"] == client and not f["end"]
                and (service is None or f.get("service") == service)]

    def observe(self, client, service):
        with self.lock:
            s = {"error_rate": 0.002, "latency_ms": 180, "db_pool_used_pct": 35, "logs": [], "recent_release": None,
                 "exception": None}
            for f in self._active(client, service):
                s["error_rate"] = max(s["error_rate"], f["error_rate"])
                if f["type"] == "bad_release":
                    s["recent_release"] = {"version": f["version"], "previous": f["previous"], "minutes_before_errors": 2}
                    s["logs"] += [f"ERROR HTTP 500 in {service} {f['version']}"]
                elif f["type"] == "db_pool_exhausted":
                    s.update(db_pool_used_pct=100, latency_ms=4200)
                    s["logs"] += ["ERROR timeout while waiting for a database connection from the pool"]
                elif f["type"] == "code_defect":
                    s["exception"] = {"type": "NullReferenceException", "where": f["where"], "feature": f["feature"]}
                    s["logs"] += [f"ERROR NullReferenceException at {f['where']} ({f['feature']})"]
                if f.get("extra_log"):
                    s["logs"].insert(0, f["extra_log"])
            return s

    def bad_minutes(self, client, now):
        with self.lock:
            return sum(f["error_rate"] * ((f["end"] or now) - f["start"]) / 60 for f in self.w["faults"] if f["client"] == client)

    # --- change (called only by the runner or an approved step) ---------
    def _clear(self, faults):
        for f in faults:
            f["end"] = self.clock.now()

    def execute(self, client, action):
        with self.lock:
            t, p = action["type"], action["params"]
            service, k = p["service"], self._key(client, p["service"])
            active = self._active(client, service)
            if t == "rollback_release":
                hit = [f for f in active if f["type"] == "bad_release"]
                if not hit:
                    raise RuntimeError("There is no newer release to roll back")
                undo = {"kind": "release", "key": k, "value": self.w["releases"][k]}
                self.w["releases"][k] = hit[-1]["previous"]
                self._clear([f for f in hit if not f.get("stubborn")])
                done = f"Rolled back {service} to {hit[-1]['previous']}"
            elif t == "set_db_pool":
                undo = {"kind": "pool", "key": k, "value": self.w["pools"].get(k, 100)}
                self.w["pools"][k] = p["size"]
                if p["size"] >= 200:
                    self._clear([f for f in active if f["type"] == "db_pool_exhausted"])
                done = f"Set the {service} connection pool to {p['size']}"
            elif t == "disable_feature":
                off = self.w["features_off"].setdefault(k, [])
                undo = {"kind": "feature", "key": k, "value": list(off)}
                off.append(p["feature"])
                self._clear([f for f in active if f["type"] == "code_defect" and f["feature"] == p["feature"]])
                done = f"Switched off {p['feature']} in {service}"
            else:
                raise RuntimeError(f"Unsupported action {t}")
            self._save()
            return {"done": done, "undo": undo}

    def undo(self, undo):
        with self.lock:
            box = {"release": "releases", "pool": "pools", "feature": "features_off"}[undo["kind"]]
            self.w[box][undo["key"]] = undo["value"]
            self._save()

    def deploy_patch(self, client, patch):
        with self.lock:
            self._clear([f for f in self._active(client, patch["service"]) if f["type"] == "code_defect" and f["feature"] == patch["feature"]])
            self._save()
            return {"done": "Merged the pull request, passed the tests, released to 10% and then 100%", "undo": None}

    def pause_rollouts(self, clients, paused=True):
        with self.lock:
            keep = [c for c in self.w["paused"] if c not in clients]
            self.w["paused"] = keep + (list(clients) if paused else [])
            self._save()

    def manual_fix(self, clients, service):
        """A person fixed it outside the workflow; the demo clears the matching faults."""
        with self.lock:
            self._clear([f for c in clients for f in self._active(c) if f.get("service") in (service, None)])
            self._save()
