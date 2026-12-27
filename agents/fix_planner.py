"""Turns a diagnosis into a proposal: a runbook action, or a draft patch for review."""


def plan_action(runbook, service):
    a = runbook["action"]
    return {"type": a["type"], "params": {**a.get("params", {}), "service": service}}


def draft_patch(diag, service):
    """Sample text. A coding agent writes the real patch in the next phase."""
    if diag["cause"] != "code_defect":
        return None
    return {"service": service, "feature": diag["feature"], "sample": True,
            "title": f"Handle missing values in the {diag['feature']} feature",
            "summary": "Checks for a missing value before the calculation and adds a test that reproduces the error."}
