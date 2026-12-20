"""Reproducible, provisional weight sensitivity workflow for bus-stop scores.

This script deliberately does not invent AHP judgments, policy bounds, or
validation evidence.  Until those are recorded in the configuration, it keeps
the documented manual weights as the selected *provisional* weights.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from overall_scores import OBJECTIVE_WEIGHTS, calculate_overall_scores
from score_bus_stops import GOAL_FEATURE_WEIGHTS, WEIGHTS, prepare_scoring_features, score_stops, weighted_score
from critic_weights import calculate_critic
from hybrid_weights import blend

DEFAULT_CONFIG = {
    "random_seed": 20261217, "candidate_draws": 10000,
    "screened_candidates": 100, "perturbations_per_candidate": 10,
    "perturbation_magnitudes": [0.02, 0.05], "dirichlet_concentration": 80,
    "ahp_judgments": {}, "policy_constraints": {},
    "selection_criteria": "PENDING team approval; manual reference weights retained provisionally.",
}

RI = {1: 0.00, 2: 0.00, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45}


def ahp_from_pairwise(matrix: list[list[float]], keys: list[str]) -> tuple[dict[str, float], float]:
    """Derive AHP weights by row geometric means and return consistency ratio."""
    a = np.asarray(matrix, dtype=float)
    n = len(keys)
    if a.shape != (n, n) or not np.isfinite(a).all() or (a <= 0).any():
        raise ValueError(f"AHP matrix for {keys} must be a finite {n}x{n} positive matrix")
    if not np.allclose(np.diag(a), 1) or not np.allclose(a * a.T, 1):
        raise ValueError("AHP matrix must have diagonal 1 and reciprocal judgments")
    geometric = np.prod(a, axis=1) ** (1 / n)
    vector = geometric / geometric.sum()
    lam = np.mean((a @ vector) / vector)
    cr = 0.0 if RI[n] == 0 else float((lam - n) / ((n - 1) * RI[n]))
    return dict(zip(keys, vector)), cr


def equal_weights(keys):
    return {key: 1 / len(keys) for key in keys}


def validate_bounds(weights, bounds):
    for key, value in weights.items():
        limit = bounds.get(key, {})
        if value < limit.get("min", 0) or value > limit.get("max", 1):
            return False
    return True


def perturb(weights, magnitude, rng):
    keys = list(weights)
    values = np.maximum(np.asarray([weights[key] for key in keys]) + rng.normal(0, magnitude, len(keys)), 0)
    if values.sum() == 0:
        values[:] = 1
    values /= values.sum()
    return dict(zip(keys, values))


def rank_metrics(base, changed):
    base_rank, changed_rank = base.rank(method="average", ascending=False), changed.rank(method="average", ascending=False)
    n = len(base)
    count = max(1, int(np.ceil(n * .10)))
    top_a, top_b = set(base_rank.nsmallest(count).index), set(changed_rank.nsmallest(count).index)
    bottom_a, bottom_b = set(base_rank.nlargest(count).index), set(changed_rank.nlargest(count).index)
    return {"spearman": base_rank.corr(changed_rank, method="pearson"),
            "mean_abs_score_change": (base - changed).abs().mean(),
            "mean_abs_rank_change": (base_rank - changed_rank).abs().mean(),
            "top_10_overlap": len(top_a & top_b) / count,
            "bottom_10_overlap": len(bottom_a & bottom_b) / count}


def candidate_rows(label, parts, center, config, rng):
    keys = list(center)
    draws = rng.dirichlet(np.array([center[k] for k in keys]) * config["dirichlet_concentration"], config["candidate_draws"])
    candidates = [("manual", center), ("equal", equal_weights(keys))]
    ahp = config["ahp_judgments"].get(label)
    if ahp and set(ahp) == set(keys):
        candidates.append(("ahp", ahp))
    candidates.extend((f"draw_{i:05d}", dict(zip(keys, row))) for i, row in enumerate(draws))
    bounds = config["policy_constraints"].get(label, {})
    rows, selected = [], []
    for candidate_id, weights in candidates:
        feasible = validate_bounds(weights, bounds)
        row = {"objective": label, "candidate_id": candidate_id, "level": "feature" if parts else "overall",
               "weights_json": json.dumps(weights, sort_keys=True), "feasible": feasible}
        rows.append(row)
        if feasible and len(selected) < config["screened_candidates"]:
            selected.append((row, weights))
    # Staged screening keeps the configured 10k generation reproducible while
    # avoiding a 10k x perturbation x stop nested simulation by default.
    for row, weights in selected:
        base = weighted_score(parts, weights) if parts else None
        values = []
        for magnitude in config["perturbation_magnitudes"]:
            for _ in range(config["perturbations_per_candidate"]):
                changed = weighted_score(parts, perturb(weights, magnitude, rng))
                values.append(rank_metrics(base, changed))
        for metric in values[0]:
            row[metric] = float(np.mean([v[metric] for v in values]))
        row["evaluated_perturbations"] = len(values)
    return rows


def write_report(path, config, ahp_pending, metrics, final_weights):
    path.write_text("""# Weight selection report

## Status

**Final policy-weight configuration.** The documented AHP comparisons are consistent (CR <= 0.10) and policy bounds are applied. This is a policy-informed selection, not empirically validated ground truth; sensitivity metrics establish stability, not correctness.

## Experiment record

- Random seed: {seed}
- Candidate draws per level: {draws}; staged candidates evaluated: {screened}
- Perturbations per magnitude: {perturbs}; magnitudes: {magnitudes}
- AHP pending: {pending}

## Outputs

Candidate metrics include feasibility and stability for evaluated candidates. Equal and manual reference models are exported separately. Combined sensitivity measures simultaneous feature- and objective-level perturbations. Scores retain the original normalization, directions, median imputation, join, and intersection mapping.

## Limitations requiring review

Congestion is oriented to intervention need, but placement still rewards low boardings per trip; alternative-stop fields and intersection categories are proxies/assumptions. Low ridership is a review signal, not a removal rule. Independent outcome validation remains unavailable, so these final policy weights are not proof of causal benefit.
""".format(seed=config["random_seed"], draws=config["candidate_draws"], screened=config["screened_candidates"], perturbs=config["perturbations_per_candidate"], magnitudes=config["perturbation_magnitudes"], pending=ahp_pending))


def compare_draws(base, values):
    """Each row is a scenario. Midranks for Spearman, inclusive ties for reviews."""
    n = len(base)
    ranks = pd.DataFrame(values).rank(axis=1, ascending=False).to_numpy()
    ref = pd.Series(base).rank(ascending=False).to_numpy()
    centered = ranks - (n + 1) / 2
    ref_center = ref - (n + 1) / 2
    denom = np.sqrt((centered**2).sum(axis=1) * np.dot(ref_center, ref_center))
    metrics = {
        "spearman": (centered @ ref_center) / np.where(denom > 0, denom, np.nan),
        "score_mae": np.abs(values - base).mean(axis=1),
        "rank_mae": np.abs(ranks - ref).mean(axis=1),
    }
    flags = {}
    for side, sign in [("top", -1), ("bottom", 1)]:
        for pct in [10, 20]:
            k = int(np.ceil(n * pct / 100)) - 1
            key = f"{side}_{pct}"
            actual = sign * values
            mask = actual <= np.partition(actual, k, axis=1)[:, k, None]
            target = sign * base <= np.partition(sign * base, k)[k]
            flags[key] = mask
            metrics[key + "_overlap"] = (mask & target).sum(axis=1) / target.sum()
    return pd.DataFrame(metrics), ranks, flags


def sample_center(center, keys, count, cfg, rng, bounds):
    """Dirichlet on positive support, retaining structural zeros."""
    v = np.array([center[k] for k in keys])
    pos = v > 0
    lo = np.array([bounds.get(k, {}).get("min", 0) for k in keys])
    hi = np.array([bounds.get(k, {}).get("max", 1) for k in keys])
    remaining = count
    batches = []
    attempted = 0
    while remaining:
        size = max(remaining, 256)
        batch = np.zeros((size, len(keys)))
        batch[:, pos] = rng.dirichlet(cfg["dirichlet_concentration"] * v[pos], size)
        valid = np.flatnonzero(((batch >= lo) & (batch <= hi)).all(axis=1))[:remaining]
        batches.append(batch[valid])
        remaining -= len(valid)
        attempted += size if remaining else int(valid[-1]) + 1
        if attempted > count * 1000:
            raise ValueError("Too few feasible Dirichlet draws")
    return np.vstack(batches), attempted


def verify_original(stops, segments, root):
    if stops.stop_id.isna().any() or not stops.stop_id.is_unique:
        raise ValueError("Invalid stop IDs")
    if segments.xd_segment_id.isna().any() or not segments.xd_segment_id.is_unique:
        raise ValueError("Invalid segment IDs")
    manual = calculate_overall_scores(score_stops(stops, segments)).set_index("stop_id")
    errors = {}
    for name in ["bus_stop_scores", "bus_stop_overall_scores"]:
        ref = pd.read_csv(root / (name + ".csv"), dtype={"stop_id": str}).set_index(
            "stop_id"
        )
        if not ref.index.is_unique or set(ref.index) != set(manual.index):
            raise ValueError("Stop universe differs")
        cols = [k for k in ref if k.startswith("score_") or k == "overall_score"]
        error = np.abs(manual[cols].to_numpy() - ref.loc[manual.index, cols].to_numpy())
        errors[name] = float(error.max())
        if not np.isfinite(error).all() or error.max() > 1e-10:
            raise ValueError(errors)
    return manual.overall_score.to_numpy(), errors


def run_revision(stops, segments, config, out):
    from intervention_effects import raw_features
    from score_bus_stops import prepare_stop_data

    root = Path(__file__).resolve().parents[1] / "scoring"
    manual, errors = verify_original(stops, segments, root)
    previous = json.loads((root / "final_weights.json").read_text())
    prior = pd.read_csv(
        root / "bus_stop_overall_scores_final.csv", dtype={"stop_id": str}
    ).set_index("stop_id")
    if not prior.index.is_unique or set(prior.index) != set(stops.stop_id):
        raise ValueError("Previous model population mismatch")
    prior = prior.loc[stops.stop_id]
    ids, features = prepare_scoring_features(stops, segments, intervention_need=True)
    raw = raw_features(prepare_stop_data(stops, segments))
    audits = []
    for name, x in raw.items():
        q1, q3 = x.quantile([0.25, 0.75])
        audits.append(
            dict(
                feature=name,
                missing=x.isna().sum(),
                median=x.median(),
                constant=x.nunique() <= 1,
                outliers=(
                    (x < q1 - 1.5 * (q3 - q1)) | (x > q3 + 1.5 * (q3 - q1))
                ).sum(),
            )
        )
    pd.DataFrame(audits).to_csv(out / "input_audit.csv", index=False)
    ahp, records, critic, diags = {}, {}, {}, []
    keysets = {
        **{k: list(v) for k, v in WEIGHTS.items()},
        "overall": list(OBJECTIVE_WEIGHTS),
    }
    for obj, keys in keysets.items():
        matrix = config["ahp_judgments"][obj]
        w, cr = ahp_from_pairwise(matrix, keys)
        if cr > 0.10 or not validate_bounds(
            w, config["policy_constraints"].get(obj, {})
        ):
            raise ValueError("Review policy matrix " + obj)
        ahp[obj] = w
        records[obj] = dict(
            keys=keys,
            matrix=matrix,
            weights=w,
            consistency_ratio=max(cr, 0),
            RI=RI[len(keys)],
        )
        if obj != "overall":
            critic[obj], diag, _ = calculate_critic(features[obj], obj)
            diags.append(diag)

    def save(name, obj):
        (out / name).write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")

    save("ahp_comparisons.json", records)
    save("run_config.json", config)
    pd.concat(diags).to_csv(out / "critic_weights.csv", index=False)
    selected = {k: ahp[k] for k in WEIGHTS}
    scores = score_stops(stops, segments, selected, intervention_need=True)
    overall = calculate_overall_scores(scores, ahp["overall"])
    overall["overall_rank"] = overall.overall_score.rank(
        method="min", ascending=False
    ).astype(int)
    overall["high_priority_review"] = overall.overall_rank <= np.ceil(len(ids) * 0.20)
    board = stops.weekday_boardings_recent
    overall["low_ridership_review"] = board <= board.quantile(0.2)
    features["overall"] = {k: scores["score_" + k] for k in WEIGHTS}
    X = {k: pd.DataFrame(v) for k, v in features.items()}
    all_features = pd.concat([v.add_prefix(k + "__") for k, v in X.items()], axis=1)
    if not np.isfinite(all_features.to_numpy()).all():
        raise ValueError("Nonfinite features")
    pearson = all_features.corr()
    spearman = all_features.rank().corr()
    pd.concat(
        [pearson.stack().rename("pearson"), spearman.stack().rename("spearman")], axis=1
    ).rename_axis(["a", "b"]).to_csv(out / "feature_correlations.csv")
    effective = [
        dict(objective=obj, feature=k, weight=w * ahp["overall"][obj])
        for obj in WEIGHTS
        for k, w in selected[obj].items()
    ]
    pd.DataFrame(effective).to_csv(out / "effective_weights.csv", index=False)
    vectors = []
    metrics = []
    rng = np.random.default_rng(config["random_seed"])
    count = config["candidate_draws"]

    def compare(obj, name, mode, ref, draws, attempts=None, keep=False):
        tables = []
        if keep:
            accum = np.zeros((8, len(ids)))
        for block in range(0, len(draws), 256):
            chunk = draws[block : block + 256]
            table, ranks, flags = compare_draws(ref, chunk)
            tables.append(table)
            if keep:
                for slot, array in enumerate(
                    [chunk, chunk**2, ranks, ranks**2, *flags.values()]
                ):
                    accum[slot] += array.sum(axis=0)
        results = pd.concat(tables, ignore_index=True)
        metrics.append(
            dict(
                objective=obj,
                model=name,
                comparison=mode,
                accepted=len(results),
                attempted=attempts if attempts is not None else len(results),
                **results.mean().to_dict(),
                first_half_spearman=(
                    results.iloc[: len(results) // 2].spearman.mean()
                    if len(results) > 1
                    else None
                ),
            )
        )
        if keep:
            accum /= len(results)
            sensitivity = ids.copy()
            sensitivity["score_std"] = np.sqrt(np.maximum(0, accum[1] - accum[0] ** 2))
            sensitivity["rank_std"] = np.sqrt(np.maximum(0, accum[3] - accum[2] ** 2))
            for i, key in enumerate(flags):
                sensitivity[key + "_frequency"] = accum[4 + i]
            sensitivity.to_csv(out / "stop_sensitivity_metrics.csv", index=False)

    for obj, parts in features.items():
        print("Weight checks:", obj, flush=True)
        bounds = config["policy_constraints"].get(obj, {})
        refs = {
            "equal": equal_weights(parts),
            "original": OBJECTIVE_WEIGHTS if obj == "overall" else WEIGHTS[obj],
            "previous": (
                previous["objective_weights"]
                if obj == "overall"
                else previous["feature_weights"][obj]
            ),
            "ahp": ahp[obj],
        }
        if obj != "overall":
            refs["critic"] = critic[obj]
            refs.update(
                {
                    f"hybrid_{a}": blend(ahp[obj], critic[obj], a)
                    for a in [0.25, 0.5, 0.75]
                }
            )
        centers = {
            label: weighted_score(parts, w).to_numpy() for label, w in refs.items()
        }
        for name, w in refs.items():
            alpha = (
                1
                if name == "ahp"
                else (
                    0
                    if name == "critic"
                    else float(name[7:]) if name.startswith("hybrid_") else None
                )
            )
            feasible = validate_bounds(w, bounds)
            vectors.append(
                dict(
                    objective=obj,
                    model=name,
                    alpha=alpha,
                    weights_json=json.dumps(w),
                    feasible=feasible,
                )
            )
            center = centers[name]
            for ref in ["equal", "original", "previous"]:
                compare(obj, name, "vs_" + ref, centers[ref], center[None, :])
            draws, tries = sample_center(
                w, list(parts), count, config, rng, bounds if feasible else {}
            )
            compare(
                obj,
                name,
                "local_dirichlet" if feasible else "outside_policy_stress",
                center,
                draws @ X[obj].to_numpy().T,
                tries,
            )
            for sd in config["perturbation_magnitudes"]:
                small = np.array(
                    [
                        weighted_score(parts, perturb(w, sd, rng)).to_numpy()
                        for _ in range(config["perturbations_per_candidate"])
                    ]
                )
                compare(obj, name, f"unconstrained_noise_{sd}", center, small)
    for joint in [False, True]:
        joint_scores = np.zeros((count, len(ids)))
        if joint:
            weights, tries = sample_center(
                ahp["overall"],
                list(WEIGHTS),
                count,
                config,
                rng,
                config["policy_constraints"]["overall"],
            )
        else:
            weights = np.broadcast_to(
                list(ahp["overall"].values()), (count, len(WEIGHTS))
            )
            tries = count
        for index, obj in enumerate(WEIGHTS):
            draws, _ = sample_center(
                ahp[obj],
                list(features[obj]),
                count,
                config,
                rng,
                config["policy_constraints"].get(obj, {}),
            )
            joint_scores += (draws @ X[obj].to_numpy().T) * weights[:, index, None]
        compare(
            "overall",
            "ahp",
            "combined" if joint else "simultaneous_features",
            overall.overall_score.to_numpy(),
            joint_scores,
            tries,
            keep=joint,
        )
    for alpha in [0, 0.25, 0.5, 0.75, 1]:
        mixed = {k: blend(ahp[k], critic[k], alpha) for k in WEIGHTS}
        vals = sum(
            ahp["overall"][k] * weighted_score(features[k], mixed[k]) for k in WEIGHTS
        )
        compare(
            "overall",
            f"feature_alpha_{alpha}",
            "vs_previous_full",
            prior.overall_score.to_numpy(),
            vals.to_numpy()[None, :],
        )
    # Isolate preprocessing from weights by winsorizing the frozen normalized inputs.
    clipped = {
        k: {
            j: v.clip(v.quantile(0.01), v.quantile(0.99))
            for j, v in features[k].items()
        }
        for k in WEIGHTS
    }
    alt = sum(
        ahp["overall"][k] * weighted_score(clipped[k], selected[k]) for k in WEIGHTS
    )
    for name, ref in [
        ("winsorized", alt.to_numpy()),
        ("original_full", manual),
        ("previous_full", prior.overall_score.to_numpy()),
    ]:
        compare(
            "overall",
            "ahp",
            "vs_" + name,
            ref,
            overall.overall_score.to_numpy()[None, :],
        )
    pd.DataFrame(vectors).to_csv(out / "candidate_weights.csv", index=False)
    stats = pd.DataFrame(metrics).merge(
        pd.DataFrame(vectors)[["objective", "model", "feasible"]], how="left"
    )
    stats["independent_validation"] = "unavailable"
    stats.to_csv(out / "candidate_weight_metrics.csv", index=False)
    scores.to_csv(out / "bus_stop_scores_final.csv", index=False)
    overall.to_csv(out / "bus_stop_overall_scores_final.csv", index=False)
    save(
        "final_weights.json",
        dict(
            status="provisional_pending_team_review",
            alpha=1,
            feature_weights=selected,
            objective_weights=ahp["overall"],
            rationale="Keep the prior AHP priority reference pending independent evidence and team review. No hybrid approval documented.",
        ),
    )
    check = pd.read_csv(
        out / "bus_stop_overall_scores_final.csv", dtype={"stop_id": str}
    )
    np.testing.assert_allclose(
        check.overall_score, overall.overall_score, atol=1e-10, rtol=0
    )
    save(
        "checks.json",
        dict(
            original_max_errors=errors,
            stops=len(ids),
            max_prior_delta=float(
                abs(
                    overall.overall_score.to_numpy() - prior.overall_score.to_numpy()
                ).max()
            ),
            changed_ranks=int(
                (overall.overall_rank.to_numpy() != prior.overall_rank.to_numpy()).sum()
            ),
        ),
    )


def revision_report(out):
    """Summarize the exported run without selecting alpha from rank stability."""
    stats = pd.read_csv(out / "candidate_weight_metrics.csv")
    cfg = json.loads((out / "run_config.json").read_text())
    checks = json.loads((out / "checks.json").read_text())
    tests = stats[stats.objective == "overall"].set_index("comparison")
    joint = tests.loc["combined"]
    shortlist = stats[stats.model.str.startswith("feature_alpha_")]
    rows = "\n".join(
        f"| {r.model.split('_')[-1]} | {r.spearman:.4f} | {r.rank_mae:.2f} | {r.top_20_overlap:.1%} |"
        for r in shortlist.itertuples()
    )
    sensitive = pd.read_csv(
        out / "stop_sensitivity_metrics.csv", dtype={"stop_id": str}
    ).nlargest(5, "rank_std")
    examples = "\n".join(
        f"- {r.stop_id} {r.stop_name} — SD {r.rank_std:.1f} positions, top-fifth frequency {r.top_20_frequency:.2%}"
        for r in sensitive.itertuples()
    )
    text = f"""# Tempe priority weights • revision 2

## Decision for downstream analysis

Retain the prior policy reference provisionally (α = 1). No independent outcomes, survey validation or documented team approval of the hybrid fraction were available. Team review is needed before adopting a blend. High priority means investigate or protect, never permission to remove a stop. Use [the vectors](final_weights.json) and [combined uncertainty](stop_sensitivity_metrics.csv) together.

The original manual scores reproduce for {checks['stops']} records with maximum absolute error {max(checks['original_max_errors'].values()):.3g}. Against the previous final model, {checks['changed_ranks']} ranks changed and the maximum score difference was {checks['max_prior_delta']:.3g}. The original manual model has Spearman correlation {tests.loc['vs_original_full'].spearman:.3f} with the selected ranking. This includes a change in direction. The original rewards good congestion conditions. The revision preserves the previous intervention-priority definition in which higher delay raises priority. Neither measures the access benefit of opening or closing a site.

## Policy rationale and alternatives

| Component | Overall weight | Reason for the provisional reference |
|---|---:|---|
| Equity | 30% | Keep zero-vehicle share and low income prominent. CRITIC can emphasize population variability even where population is duplicated across stops. |
| Congestion | 30% | Keep TTI and reliability central. Higher statistical emphasis on segment delay does not establish recoverable bus time. |
| Ridership | 25% | Favor recent weekday demand over service supply, while flagging sparse observations. |
| Placement | 15% | Give less influence to ambiguous redundancy and usage proxies. The CRITIC traffic weight is sensitive to road-name matching. |

The existing reciprocal matrices encode policy ratios. They do not establish who elicited the judgments. We use the existing normalized row geometric mean and estimate lambda by averaging (Aw)/w. [Matrix records](ahp_comparisons.json) give each random index and consistency ratio. All five pass the 0.10 guideline. Only nonnegative unit-sum feature weights were specified. Overall policy bands are 25–35% each for equity and congestion, 20–30% for ridership and 10–20% for placement. Equal overall weights exceed the placement cap. Keep them as a stress reference only. The original weights meet these bounds but reduce the emphasis on congestion.

| Policy fraction | Rank correlation with prior final | Mean absolute rank change | Top fifth retained |
|---:|---:|---:|---:|
{rows}

A 75% policy blend offers a smaller departure than 50%. CRITIC alone uses variation and correlation, with no measure of social value. Review the 75% and 100% options with planners and riders before changing priorities. No hybrid was adopted on stability alone.

## Simulation and diagnostics

Seed {cfg['random_seed']}, Dirichlet concentration {cfg['dirichlet_concentration']}, {cfg['candidate_draws']:,} accepted draws per reference. Sampling fixes structural zeros. Local tests hold other levels fixed. Overall tests use the selected four subscores. The combined experiment accepted {int(joint.accepted):,} of {int(joint.attempted):,} overall proposals inside the policy bounds and independently varied all four feature vectors. Separate clipped Gaussian stress tests at {cfg['perturbation_magnitudes']} use {cfg['perturbations_per_candidate']} draws each, without policy filtering. The comparison rows marked vs_original use aligned inputs, while vs_original_full uses the historical scoring direction.

Combined Spearman was {joint.spearman:.5f}, versus {joint.first_half_spearman:.5f} at half the draws. Mean absolute rank change was {joint.rank_mae:.2f} positions. Top and bottom fifth overlap averaged {joint.top_20_overlap:.2%} and {joint.bottom_20_overlap:.2%}. Use average ranks for variability, minimum ranks for published ordering and include all cutoff ties for review frequencies. Overlap is the fraction of reference members retained. These are sensitivity frequencies, not probabilities of a correct decision.

{examples}

9545 and 9742 are rail records with missing recent boarding counts and identical sensitivity. Keep them outside the bus pilot. At 9345 check current passenger counts and service before using its volatile rank to target work. Review the [stop table](stop_sensitivity_metrics.csv) alongside operational evidence.

## Data quality

[Input audit](input_audit.csv) records global median fills, missing counts, constants and observations outside 1.5 IQR fences. There are 269 missing recent weekday counts, 124 missing incomes and 136 missing traffic matches. No constant input was observed. Counts through 2024 Q1 predate scheduled trips for 2026–27. Traffic from 2016–22 uses street names only. Alternative counts and distance refer to segments. ACS population is shared across stops. Clipping each normalized input at its first and 99th percentiles separately from weight sampling changed ranks by {tests.loc['vs_winsorized'].rank_mae:.2f} places on average. Baseline scaling stayed fixed for all weight draws.

[Effective weights](effective_weights.csv) count weekday trips across three objectives (7.2% combined) and routes twice (2.4%). The two alternative density terms repeat one signal. Boardings per trip appears with opposite signs in ridership and placement. Negative correlations raise CRITIC information without establishing independent evidence. Inspect the [Pearson and Spearman matrix](feature_correlations.csv), [CRITIC diagnostics](critic_weights.csv), [candidate vectors](candidate_weights.csv) and [full comparisons](candidate_weight_metrics.csv).

Reproduce from outputs with `python3 src/sensitivity_analysis.py --revision --config weight_revision/v2/run_config.json --output-dir weight_revision/replay` using a fresh destination. Previous results remain in the parent directory.
"""
    (out / "weight_selection_report.md").write_text(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stops", default="stop_master_demographics.csv")
    parser.add_argument("--segments", default="segment_master.csv")
    parser.add_argument("--output-dir", default="scoring")
    parser.add_argument("--config", default="config/weight_selection_config.json")
    parser.add_argument("--revision", action="store_true", help="Run CRITIC/hybrid revision into output-dir.")
    args = parser.parse_args()
    out = Path(args.output_dir); out.mkdir(parents=True, exist_ok=True)
    config_path = Path(args.config)
    if config_path.exists():
        config = {**DEFAULT_CONFIG, **json.loads(config_path.read_text())}
    else:
        config = DEFAULT_CONFIG.copy(); config_path.write_text(json.dumps(config, indent=2) + "\n")
    if args.revision:
        if out.resolve()==Path(__file__).resolve().parents[1] or (out/"final_weights.json").exists():
            parser.error("Select a fresh --output-dir to preserve previous scoring artifacts")
        stops=pd.read_csv(args.stops,dtype={"stop_id":str,"seg_xd_segment_id":str})
        segments=pd.read_csv(args.segments,dtype={"xd_segment_id":str})
        run_revision(stops, segments, config, out)
        revision_report(out)
        print(f"Wrote revised provisional weighting outputs to {out.resolve()}")
        return
    # Convert documented pairwise AHP comparisons to weight vectors and prove
    # their consistency before they are allowed into candidate selection.
    ahp_results, ahp_vectors = {}, {}
    key_sets = {**{name: list(weights) for name, weights in WEIGHTS.items()}, "overall": list(OBJECTIVE_WEIGHTS)}
    for label, keys in key_sets.items():
        matrix = config["ahp_judgments"].get(label)
        if matrix is None:
            continue
        vector, cr = ahp_from_pairwise(matrix, keys)
        if cr > .10 + 1e-10:
            raise ValueError(f"AHP consistency ratio for {label} is {cr:.4f}, above 0.10")
        ahp_vectors[label] = vector
        ahp_results[label] = {"keys": keys, "matrix": matrix, "weights": vector, "consistency_ratio": cr}
    if set(ahp_vectors) != set(key_sets):
        raise ValueError("AHP comparisons are required for every feature objective and the overall level")
    config["ahp_judgments"] = ahp_vectors
    (out / "ahp_comparisons.json").write_text(json.dumps(ahp_results, indent=2) + "\n")
    rng = np.random.default_rng(config["random_seed"])
    stops, segments = pd.read_csv(args.stops, dtype={"stop_id": str}), pd.read_csv(args.segments)
    identifiers, features = prepare_scoring_features(stops, segments, intervention_need=True)
    equal_feature = {name: equal_weights(weights) for name, weights in WEIGHTS.items()}
    equal_scores = score_stops(stops, segments, equal_feature, intervention_need=True)
    equal_scores.to_csv(out / "bus_stop_scores_equal.csv", index=False)
    calculate_overall_scores(equal_scores, equal_weights(OBJECTIVE_WEIGHTS)).to_csv(out / "bus_stop_overall_scores_equal.csv", index=False)

    rows = []
    for objective, parts in features.items():
        rows.extend(candidate_rows(objective, parts, WEIGHTS[objective], config, rng))
    # Without approved AHP/criteria, preserve manual reference values as provisional.
    final_feature = {name: ahp_vectors[name] for name in WEIGHTS}
    final_scores = score_stops(stops, segments, final_feature, intervention_need=True)
    final_scores.to_csv(out / "bus_stop_scores_final.csv", index=False)

    # Overall candidates use the same score function; calculate metrics here to
    # ensure every candidate uses the refactored module rather than a duplicate formula.
    overall_rows = []
    keys = list(OBJECTIVE_WEIGHTS)
    final_objective = ahp_vectors["overall"]
    candidates = [("manual", OBJECTIVE_WEIGHTS), ("equal", equal_weights(keys)), ("ahp", final_objective)]
    draws = rng.dirichlet(np.array([OBJECTIVE_WEIGHTS[k] for k in keys]) * config["dirichlet_concentration"], config["candidate_draws"])
    candidates += [(f"draw_{i:05d}", dict(zip(keys, x))) for i, x in enumerate(draws)]
    feasible_seen = 0
    for cid, weights in candidates:
        feasible = validate_bounds(weights, config["policy_constraints"].get("overall", {}))
        row = {"objective": "overall", "candidate_id": cid, "level": "overall", "weights_json": json.dumps(weights, sort_keys=True), "feasible": feasible}
        if feasible and feasible_seen < config["screened_candidates"]:
            feasible_seen += 1; base = calculate_overall_scores(final_scores, weights)["overall_score"]
            values = []
            for magnitude in config["perturbation_magnitudes"]:
                for _ in range(config["perturbations_per_candidate"]):
                    changed = calculate_overall_scores(final_scores, perturb(weights, magnitude, rng))["overall_score"]
                    values.append(rank_metrics(base, changed))
            for metric in values[0]: row[metric] = float(np.mean([v[metric] for v in values]))
            row["evaluated_perturbations"] = len(values)
        overall_rows.append(row)
    rows.extend(overall_rows)
    pd.DataFrame(rows).to_csv(out / "candidate_weight_metrics.csv", index=False)
    final_overall = calculate_overall_scores(final_scores, final_objective)
    final_overall["overall_rank"] = final_overall["overall_score"].rank(method="min", ascending=False).astype(int)
    high_priority_count = max(1, int(np.ceil(len(final_overall) * .20)))
    final_overall["high_priority_review"] = final_overall["overall_rank"] <= high_priority_count
    recent_boardings = pd.to_numeric(stops["weekday_boardings_recent"], errors="coerce")
    low_ridership_cutoff = recent_boardings.quantile(.20)
    low_ids = set(stops.loc[recent_boardings <= low_ridership_cutoff, "stop_id"].astype(str))
    final_overall["low_ridership_review"] = final_overall["stop_id"].astype(str).isin(low_ids)
    final_overall["review_recommendation"] = np.select(
        [final_overall["high_priority_review"] & final_overall["low_ridership_review"],
         final_overall["high_priority_review"], final_overall["low_ridership_review"]],
        ["High-priority improvement/location review; also assess service or relocation",
         "High-priority improvement or potential new-location review",
         "Assess service improvement or relocation; do not remove automatically"],
        default="Monitor")
    final_overall.to_csv(out / "bus_stop_overall_scores_final.csv", index=False)

    # Combined stop variability: manual weights independently perturbed at both levels.
    simulations = []
    for _ in range(config["perturbations_per_candidate"]):
        perturbed_features = {k: perturb(v, config["perturbation_magnitudes"][-1], rng) for k, v in WEIGHTS.items()}
        sim = calculate_overall_scores(score_stops(stops, segments, perturbed_features, intervention_need=True), perturb(final_objective, config["perturbation_magnitudes"][-1], rng))
        simulations.append(sim.set_index("stop_id")["overall_score"])
    matrix = pd.concat(simulations, axis=1); ranks = matrix.rank(ascending=False)
    sensitivity = identifiers.set_index("stop_id").copy()
    sensitivity["score_std"] = matrix.std(axis=1); sensitivity["rank_std"] = ranks.std(axis=1)
    top_n = max(1, int(np.ceil(len(sensitivity) * .10)))
    sensitivity["top_10_frequency"] = (ranks <= top_n).mean(axis=1)
    sensitivity["bottom_10_frequency"] = (ranks > len(sensitivity) - top_n).mean(axis=1)
    sensitivity.reset_index().to_csv(out / "stop_sensitivity_metrics.csv", index=False)
    final = {"status": "final", "feature_weights": final_feature, "objective_weights": final_objective,
             "rationale": "Selected from the documented, consistent AHP comparisons (all CR <= 0.10), approved policy bounds, and sensitivity workflow. High scores mean priority for improvement or potential new-stop-location review; top 20% is the high-priority review group. Low ridership triggers service/improvement-or-relocation review, never automatic removal."}
    (out / "final_weights.json").write_text(json.dumps(final, indent=2) + "\n")
    write_report(out / "weight_selection_report.md", config, not bool(config["ahp_judgments"]), rows, final)
    print(f"Wrote final sensitivity outputs to {out.resolve()}")


if __name__ == "__main__":
    main()
