# GSaralCloud AI DevOps and SRE Demo

GSaralCloud is developing a managed platform that helps teams detect, investigate and resolve production issues safely. It brings DevOps, SRE and AIOps into one governed workflow.

AI investigates and proposes. Policy decides. People stay in control.

Overview of the GSaralCloud platform, its incident process and its DevOps, SRE and AIOps work

Download the overview as a PDF >> gsaralcloud-aiops-overview.pdf

How it works

1.Detect: an alert or ticket opens an incident.

2.Investigate: AI agents gather evidence and suggest a likely cause and fix.

3.Decide: a policy gate checks every action. If the risk is high or the cause is unclear, an engineer takes over.

4.Restore: service comes back first, using approved actions only.

5.Fix: the cause is fixed in code, then tested and reviewed before release.

6.Learn: reviewed lessons are saved to help with the next case.

Areas of work

Area	What it covers
DevOps	CI/CD, infrastructure as code, GitOps, security checks in the pipeline
SRE	Service level objectives, observability, on-call, incident response, safe releases
AIOps	AI-assisted root cause analysis, knowledge base, governed and auditable remediation
Design principles
Governed: AI does not act on its own authority. Every action passes a policy check.
Reversible: changes are planned with a way to undo them.
Accountable: actions are recorded, and engineers own the result.
Flexible: designed for cloud, on-premises and hybrid environments.
About this repository

This is a public overview. Detailed architecture, configuration and implementation are proprietary to GSaralCloud and are not included.

Website: gsaralcloud.co.in

Takes a support issue through eight stages, decides how much may happen without a person, and shows every step on a dashboard.

Here is how it is.

<img width="1364" height="1740" alt="DevOps-Demo" src="https://github.com/user-attachments/assets/2a3eff9b-2133-4a37-b17c-70ee581cb312" />




**Status: working demo core.** The workflow, policy, knowledge base, approvals, runbook history and dashboard are real code. The eShop applications are simulated. Do not connect it to a client system yet; see [docs/roadmap.md](docs/roadmap.md).

## Run it

With Docker:

```
docker compose up --build -d --wait
```

See [docs/docker-desktop.md](docs/docker-desktop.md) for Windows steps and problems.

Or with Python 3.11 or later:

```
pip install -r requirements.txt
uvicorn portal.api:api --port 8080
```

Open http://localhost:8080, pick an issue and press **Raise this issue**.

```
pytest                                   # run the tests
python -m testing.record_demo demo.html  # one-file replay for a client meeting
```

## Stages and levels

Stages: Detect, Triage, Diagnose, Decide, Approve, Fix, Verify, Learn.

| Level | Meaning | Where it stops |
|---|---|---|
| 1 Auto-fix | Proven, low risk, easy to undo | Runs all eight stages |
| 2 Approve and fix | Proven, medium risk | Stage 5, one approval |
| 3 Investigate | Unknown cause | Stage 5, red flag with a draft patch |
| 4 Planned change | Business, data, security or design | Stage 5, red flag and change ticket |
| 5 Multi-client change | Shared by several clients | Stage 5, red flag, releases paused |

## Folders

| Folder | What it holds |
|---|---|
| `portal/` | API and dashboard |
| `core/` | Workflow, policy, knowledge base, runbook registry, signed execution, reports |
| `agents/` | Investigator, fix planner, verifier. None can run a command |
| `integrations/` | eShop simulator, HolmesGPT, Jira, Slack |
| `policies/` | Level rules for OPA and the shared limits |
| `runbooks/` | Approved fixes |
| `clients/` | One client pack per client |
| `testing/` | Demo scenarios, tests, replay recorder |
| `docs/` | Dashboard guide, client onboarding, roadmap |
