"""Client packs: everything that differs between clients lives in clients/<id>/."""
from pathlib import Path

import yaml

REQUIRED = ("id", "name", "jira_project", "slo", "services", "allowed_actions", "approvers", "auto_fix")


class Tenants:
    def __init__(self, root: Path):
        self.packs, self.knowledge = {}, {}
        for f in sorted(root.glob("*/client.yaml")):
            pack = yaml.safe_load(f.read_text(encoding="utf-8"))
            missing = [k for k in REQUIRED if k not in pack]
            if missing:
                raise ValueError(f"{f}: missing {', '.join(missing)}")
            if pack["id"] != f.parent.name:
                raise ValueError(f"{f}: id must match the folder name")
            for level in (2, 3, 4, 5):
                if level not in pack["approvers"]:
                    raise ValueError(f"{f}: approvers for level {level} are missing")
            self.packs[pack["id"]] = pack
            kb = f.parent / "knowledge.yaml"
            self.knowledge[pack["id"]] = yaml.safe_load(kb.read_text(encoding="utf-8")) if kb.exists() else []

    def get(self, client):
        if client not in self.packs:
            raise KeyError(f"Unknown client: {client}")
        return self.packs[client]

    def using_component(self, name):
        return [c for c, p in self.packs.items() if name in p.get("components", {})]
