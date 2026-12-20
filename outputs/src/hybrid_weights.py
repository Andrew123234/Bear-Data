"""Transparent AHP/CRITIC convex weight blends."""
from __future__ import annotations

def blend(ahp: dict[str, float], critic: dict[str, float], alpha: float) -> dict[str, float]:
    if set(ahp) != set(critic) or not 0 <= alpha <= 1:
        raise ValueError("Matching keys and alpha in [0, 1] are required")
    result = {key: alpha * ahp[key] + (1 - alpha) * critic[key] for key in ahp}
    total = sum(result.values())
    return {key: value / total for key, value in result.items()}
