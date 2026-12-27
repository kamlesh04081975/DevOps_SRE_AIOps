package gsaralcloud.level

import rego.v1

# Decides the support level (1-5) of an incident.
# core/policy_engine.py holds the same rules for running without OPA;
# testing/test_policy.py checks that both give the same answer.

limits := data.limits

level5 contains "shared_change" if input.change_type == "shared"
level5 contains "many_clients" if input.affected_clients > 1

level4 contains "planned_change" if input.change_type in limits.planned_change_types

level3 contains "no_known_fix" if not input.known
level3 contains "no_approved_runbook" if not input.has_runbook
level3 contains "low_confidence" if input.confidence < limits.min_confidence

level2 contains "sensitive_category" if input.category in limits.never_auto_categories
level2 contains "not_reversible" if not input.reversible
level2 contains "runbook_needs_approval" if input.runbook_level > 1
level2 contains "client_requires_approval" if not input.client_auto_fix
level2 contains "suspicious_content" if input.content_flagged
level2 contains "kill_switch_on" if input.kill_switch

decision := {"level": 5, "reasons": level5} if {
	count(level5) > 0
} else := {"level": 4, "reasons": level4} if {
	count(level4) > 0
} else := {"level": 3, "reasons": level3} if {
	count(level3) > 0
} else := {"level": 2, "reasons": level2} if {
	count(level2) > 0
} else := {"level": 1, "reasons": {"proven_low_risk"}}
