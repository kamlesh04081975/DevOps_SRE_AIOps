"""Checks the service after a fix. It looks at fresh measurements only, not at the diagnosis."""


def healthy(seen, slo):
    return (seen["error_rate"] <= slo["max_error_rate"] and seen["latency_ms"] <= slo["max_latency_ms"]
            and seen["db_pool_used_pct"] < 80)


def describe(seen, slo):
    return (f"Errors {seen['error_rate']:.1%} (limit {slo['max_error_rate']:.0%}), "
            f"latency {seen['latency_ms']} ms (limit {slo['max_latency_ms']}), database pool {seen['db_pool_used_pct']}%")
