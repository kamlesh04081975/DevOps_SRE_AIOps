# Adding a client

1. Copy `clients/demo-retail` to `clients/<new-id>`. The `id` in `client.yaml` must match the folder name.
2. Set the services, SLO, approvers, shared components and `allowed_actions`.
3. Start with `auto_fix: false`. Every fix then needs approval.
4. Put approved past incidents in `knowledge.yaml`: symptom, cause, `cause_code`, fix, proof and runbook. Remove personal data and secrets first.
5. Run `pytest`, then restart the portal.

`cause_code` must be one the investigator knows: `bad_release`, `db_pool_exhausted` or `code_defect` (with a `feature`).

A new **kind** of cause also needs a rule in `agents/investigator.py`, a runbook, and an entry in each client's `allowed_actions`. That is a framework change, not client setup.

## How a runbook earns level 1

Five clean approved runs in a row, the fix can be undone, the client has `auto_fix: true`, and a person allows it. Database, access, network, security and deletion runbooks never qualify. One failed fix sends a runbook back to level 2.
