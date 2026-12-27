"""Signed actions and the client-side runner that checks them before doing anything."""
import hashlib
import hmac
import json
import os
import secrets
import threading

POOL_RANGE = (50, 300)


class ActionRefused(Exception):
    pass


class Signer:
    def __init__(self, key=None):
        self.key = (key or os.environ.get("GSC_SIGNING_KEY") or secrets.token_hex(32)).encode()

    def _mac(self, body):
        return hmac.new(self.key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()

    def sign(self, client, incident, action, now, minutes=60):
        body = {"client": client, "incident": incident, "action": action, "expires": now + minutes * 60,
                "nonce": secrets.token_hex(8)}
        return {**body, "signature": self._mac(body)}

    def check(self, order):
        body = {k: v for k, v in order.items() if k != "signature"}
        return hmac.compare_digest(self._mac(body), order.get("signature", ""))


class Runner:
    """Stands for the outbound-only runner in one client's account."""
    def __init__(self, pack, signer, env, clock):
        self.pack, self.signer, self.env, self.clock = pack, signer, env, clock
        self._used, self._lock = set(), threading.Lock()

    def run(self, order):
        if not self.signer.check(order):
            raise ActionRefused("The signature is not valid")
        if order["client"] != self.pack["id"]:
            raise ActionRefused("The action is for another client")
        if order["expires"] < self.clock.now():
            raise ActionRefused("The approval has expired")
        a, p = order["action"], order["action"].get("params", {})
        if a["type"] not in self.pack["allowed_actions"]:
            raise ActionRefused(f"{a['type']} is not on this client's allowed list")
        if p.get("service") not in self.pack["services"]:
            raise ActionRefused("Unknown service")
        if a["type"] == "set_db_pool" and not POOL_RANGE[0] <= p.get("size", 0) <= POOL_RANGE[1]:
            raise ActionRefused("The pool size is outside the tested range")
        with self._lock:
            if order["nonce"] in self._used:
                raise ActionRefused("The action was already used")
            self._used.add(order["nonce"])
        return self.env.execute(self.pack["id"], a)
