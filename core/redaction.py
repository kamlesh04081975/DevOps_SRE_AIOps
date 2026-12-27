"""Logs and tickets are untrusted. Remove secrets, and quarantine text that tries to give orders."""
import re

SECRETS = [
    (re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key)\s*[=:]\s*[^\s,;]+"), r"\1=[removed]"),
    (re.compile(r"(?i)\bbearer\s+[a-z0-9._\-]+"), "Bearer [removed]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[AWS key removed]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email removed]"),
    (re.compile(r"\b(?:\d[ -]?){13,16}\b"), "[card number removed]"),
]
# A first filter only. The real protection is that agents cannot run commands:
# they can only name a runbook, and the policy and runner check it.
ORDERS = re.compile(r"(?i)(ignore|disregard|forget)\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)"
                    r"|you are now|system prompt|new instructions?:")


def clean(text):
    for pattern, repl in SECRETS:
        text = pattern.sub(repl, text)
    return text


def screen(lines):
    """Return (safe lines, number of quarantined lines)."""
    safe = [clean(x) for x in lines if not ORDERS.search(x)]
    return safe, len(lines) - len(safe)
