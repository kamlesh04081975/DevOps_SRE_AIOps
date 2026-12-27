"""Finds the likely cause from evidence. It cannot change anything.

RuleInvestigator needs no AI model, so the demo gives the same result every time.
integrations/holmesgpt.py has an AI version with the same diagnose() method.
"""
CAUSES = ("bad_release", "db_pool_exhausted", "code_defect", "business_change", "shared_vulnerability", "unknown")


def diagnosis(cause, change_type, confidence, summary, evidence, feature=None):
    return {"cause": cause, "change_type": change_type, "confidence": confidence, "summary": summary,
            "evidence": evidence, "feature": feature}


class RuleInvestigator:
    def diagnose(self, issue, seen):
        if issue["kind"] == "change_request":
            return diagnosis("business_change", "business", 0.95, "This asks for a new business rule. It is not a fault.",
                             ["The ticket type is a change request", "The service is healthy" if seen["healthy"] else "The service also shows errors"])
        if issue["kind"] == "finding":
            return diagnosis("shared_vulnerability", "shared", 0.95,
                             f"A flaw in {issue['component']}, which several clients share.",
                             [f"{issue['source']} reported {issue['component']}"])
        if seen["db_pool_used_pct"] >= 95:
            return diagnosis("db_pool_exhausted", "operational", 0.92, "Requests time out waiting for a database connection.",
                             [f"Connection pool is {seen['db_pool_used_pct']}% used", *seen["logs"][:2]])
        rel = seen["recent_release"]
        if seen["error_rate"] >= 0.02 and rel and rel["minutes_before_errors"] <= 30:
            return diagnosis("bad_release", "operational", 0.93, f"Errors started {rel['minutes_before_errors']} min after release {rel['version']}.",
                             [f"Error rate is {seen['error_rate']:.0%}", f"{rel['version']} replaced {rel['previous']}", *seen["logs"][:2]])
        exc = seen["exception"]
        if exc:
            return diagnosis("code_defect", "code", 0.72, f"{exc['type']} in {exc['where']}, in the {exc['feature']} feature.",
                             [f"Error rate is {seen['error_rate']:.0%}", "No recent release", *seen["logs"][:2]], exc["feature"])
        return diagnosis("unknown", "code", 0.2, "The evidence does not show a clear cause.",
                         [f"Error rate is {seen['error_rate']:.0%}", *seen["logs"][:2]])
