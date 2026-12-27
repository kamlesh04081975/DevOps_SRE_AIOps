# What is real, and what comes next

| Part | Now | Next |
|---|---|---|
| Application | Simulated eShop | One real eShop on Docker Desktop Kubernetes, with fault injection |
| Investigation | Fixed rules, same answer every time | HolmesGPT (adapter included, tested against a stub) |
| Code patch | Sample text | Coding agent opens a GitHub pull request, GitHub Actions tests it |
| Release and rollback | Simulated | Argo CD and Argo Rollouts, through the client runner |
| Jira, Slack | Local by default; adapters tested against stubs | Test on a real Jira site and Slack workspace |
| Knowledge search | Word matching | pgvector with embeddings |
| Workflow engine | SQLite, one process; restart-safe | Temporal |
| Policy | OPA or the same rules in Python | OPA only |
| Client runner | Same process, signed orders | Separate outbound-only service in the client's account, public-key signatures |
| Sign-in | None; people type a name and choose a role | SSO, with roles from the identity provider |
| Audit | Kept in each incident | Write-once storage |

**Before any client system is connected:** sign-in, the separate runner, tested rollback on real Kubernetes, and a security review.

## Suggested order

1. Real eShop on Docker Desktop Kubernetes, with Prometheus alerts, for the bad release only.
2. Real rollback through Argo.
3. HolmesGPT, scored against the fixed rules on repeated runs.
4. Real Jira and Slack.
5. Database connections, then the code patch.

## Changes from the first folder plan

- Eleven agents became three. Kubernetes, database and infrastructure knowledge belongs in tools and runbooks.
- IncidentFox, Robusta and K8sGPT are left out: licence limits, or overlap with HolmesGPT.
- `automation/` and `runbooks/` are one folder, so a fix is defined in one place.
- One demo client became three, to show separate data and different rules.
- Empty folders are not included. Terraform, Helm and Argo CD arrive with the real eShop.
