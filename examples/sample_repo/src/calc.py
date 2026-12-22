"""Tiny calculator module used by the triage demo (synthetic sample project)."""


def add(a, b):
    return a + b[0]  # BUG: b is an int, not a sequence; should be a + b


def divide(a, b):
    if b == 0:
        raise ValueError("division by zero")
    return a / b
