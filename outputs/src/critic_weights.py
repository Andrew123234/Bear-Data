"""CRITIC feature-weight diagnostics for already-normalized score features."""
from __future__ import annotations
import numpy as np
import pandas as pd


def calculate_critic(parts: dict[str, pd.Series], objective: str):
    """Return CRITIC weights, diagnostics, and Pearson correlations.

    Constant columns receive zero weight.  This is a statistical reference,
    not a measure of social or causal importance.
    """
    frame = pd.DataFrame(parts).apply(pd.to_numeric, errors="coerce")
    frame = frame.replace([np.inf, -np.inf], np.nan).fillna(frame.median()).fillna(.5)
    sd = frame.std(ddof=0)
    nonconstant = sd[sd > 0].index.tolist()
    corr = frame[nonconstant].corr(method="pearson") if nonconstant else pd.DataFrame()
    info = pd.Series(0.0, index=frame.columns)
    if nonconstant:
        info.loc[nonconstant] = sd.loc[nonconstant] * (1 - corr).sum(axis=1)
    total = info.sum()
    fallback = total <= 0 or not np.isfinite(total)
    weights = pd.Series(1 / len(frame.columns), index=frame.columns) if fallback else info / total
    diagnostics = pd.DataFrame({"objective": objective, "feature": frame.columns,
                                "std_dev": sd.reindex(frame.columns).values,
                                "information_score": info.values,
                                "critic_weight": weights.values,
                                "constant": ~frame.columns.isin(nonconstant),
                                "fallback_equal_weight": fallback})
    correlations = corr.stack().rename("pearson_correlation").reset_index()
    if not correlations.empty:
        correlations.columns = ["feature_a", "feature_b", "pearson_correlation"]
        correlations.insert(0, "objective", objective)
    return weights.to_dict(), diagnostics, correlations
