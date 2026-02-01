"""Market Analytics Dashboard — analytics package initializer.

Lightweight __init__ so test runner and imports treat `analytics` as a package.
Keep imports minimal to avoid side-effects at import time.
"""

__all__ = [
    "db",
    "fetch",
    "transform",
    "refresh",
    "instruments_seed",
    "metrics",
]

__version__ = "0.0.0"
