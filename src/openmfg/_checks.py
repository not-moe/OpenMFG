"""Shared input checks."""

import math


def require_positive(**values: float) -> None:
    """Raise ValueError if any value is not a finite number above zero."""
    for name, value in values.items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a finite number greater than zero, got {value}")
