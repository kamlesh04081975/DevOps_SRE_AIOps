"""Numbers for the dashboard. Every figure is counted from stored incidents."""
FIXED = ("auto_fixed", "approved_fixed", "engineer_fixed", "planned_change")


def summary(incidents, tenants, env, now, client=None):
    inc = [i for i in incidents if not client or client in i["affected"]]
    fixed = [i for i in inc if i["outcome"] in FIXED]
    clients = [client] if client else list(tenants.packs)
    budgets = []
    for c in clients:
        slo = tenants.get(c)["slo"]["availability"]
        allowed = (100 - slo) / 100 * 30 * 24 * 60
        used = env.bad_minutes(c, now)
        budgets.append({"client": c, "name": tenants.get(c)["name"], "slo": slo,
                        "used_pct": round(100 * used / allowed, 1)})
    return {
        "total": len(inc),
        "running": sum(i["state"] == "running" for i in inc),
        "waiting": sum(i["state"] in ("waiting", "scheduled") for i in inc),
        "red_flags": sum(i["state"] == "red_flag" for i in inc),
        "fixed": len(fixed),
        "fixed_no_human": sum(i["outcome"] == "auto_fixed" for i in inc),
        "human_steps": sum(i["human_steps"] for i in inc),
        "failed_fixes": sum(any(s["status"] == "failed" and s["name"] in ("Fix", "Verify") for s in i["stages"]) or i["had_failure"] for i in inc),
        "budgets": budgets,
        "journeys": journeys(inc),
    }


def journeys(incidents):
    """Issue types seen more than once by a client, with the level each time."""
    seen = {}
    for i in incidents:
        d = i.get("diagnosis")
        if i["level"] and d and d["cause"] != "unknown":
            key = (i["client"], d["cause"], d.get("feature") or "")
            seen.setdefault(key, []).append(i["level"])
    return [{"client": c, "cause": cause, "feature": f, "levels": lv} for (c, cause, f), lv in seen.items() if len(lv) > 1]
