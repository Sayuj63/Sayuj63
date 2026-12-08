"""python scripts/test_build.py — checks the logic that turns days into numbers."""
from build import streaks, wrap

d = lambda *ns: {f"2026-01-{i + 1:02d}": n for i, n in enumerate(ns)}
assert streaks(d(1, 1, 0, 2, 3, 1)) == (3, "2026-01-04", 3)
assert streaks(d(1, 1, 1, 0, 5, 0)) == (1, "2026-01-05", 3)  # today empty: streak still alive from yesterday
assert streaks(d(0, 0, 0)) == (0, None, 0)
assert wrap("aa bb cc", 5) == ["aa bb", "cc"]
print("ok")
