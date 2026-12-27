# Run it on Docker Desktop

Everything runs on your own computer. Nothing is sent to a cloud service unless you add keys for Jira, Slack or HolmesGPT.

## Start

1. Start Docker Desktop and wait until it says the engine is running.
2. Unzip the framework and open a terminal (PowerShell on Windows) in the folder that holds `docker-compose.yml`.
3. Run:

   ```
   docker compose up --build -d --wait
   ```

4. Open http://localhost:8080
5. Check http://localhost:8080/api/health. It should say `"policy": "OPA"`.

The first start downloads two base images and the Python packages, so it needs internet. Later starts do not.

## Everyday commands

| To do this | Run |
|---|---|
| Stop, keep the issues | `docker compose down` |
| Start again | `docker compose up -d --wait` |
| Stop and delete all issues | `docker compose down -v` |
| See what is happening | `docker compose logs -f portal` |
| Use another port | PowerShell: `$env:GSC_PORT=8090; docker compose up -d --wait` |
| Apply a changed client pack or runbook | `docker compose up --build -d --wait` |

## If something goes wrong

| What you see | What to do |
|---|---|
| Cannot connect to the Docker daemon | Docker Desktop is not running yet |
| Port is already allocated | Use another port, as above |
| Every issue becomes level 3, "policy service did not answer" | Run `docker compose ps`. If `opa` is not running, run `docker compose logs opa` |
| Image download fails | Check the internet connection, VPN or company proxy |

## Next: the real eShop, also on this computer

Docker Desktop includes Kubernetes, so no separate K3s is needed. The plan is one real eShop with its databases, Prometheus and Argo, plus this framework. The other two demo clients stay simulated to save memory.
