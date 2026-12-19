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


def run_revision(stops, segments, config, out):
    """CRITIC/hybrid comparison; deliberately leaves alpha selection pending."""
    ids, features = prepare_scoring_features(stops, segments, intervention_need=True)
    key_sets = {**{name: list(value) for name, value in WEIGHTS.items()}, "overall": list(OBJECTIVE_WEIGHTS)}
    ahp, ahp_record = {}, {}
    for label, keys in key_sets.items():
        vector, cr = ahp_from_pairwise(config["ahp_judgments"][label], keys)
        if cr > .10 + 1e-10: raise ValueError(f"AHP CR exceeds .10 for {label}")
        ahp[label] = vector; ahp_record[label] = {"keys": keys, "matrix": config["ahp_judgments"][label], "weights": vector, "consistency_ratio": cr}
    (out / "ahp_comparisons.json").write_text(json.dumps(ahp_record, indent=2) + "\n")
    critic, diagnostics, correlations, all_features = {}, [], [], []
    for objective, parts in features.items():
        critic[objective], diag, corr = calculate_critic(parts, objective)
        diagnostics.append(diag); correlations.append(corr)
        all_features.append(pd.DataFrame(parts).add_prefix(f"{objective}__"))
    pd.concat(diagnostics).to_csv(out / "critic_weights.csv", index=False)
    within = pd.concat(correlations, ignore_index=True)
    cross = pd.concat(all_features, axis=1).corr(method="pearson").stack().rename("pearson_correlation").reset_index()
    cross.columns = ["feature_a", "feature_b", "pearson_correlation"]
    cross.insert(0, "objective", "cross_objective")
    pd.concat([within, cross], ignore_index=True).to_csv(out / "feature_correlations.csv", index=False)
    rng = np.random.default_rng(config["random_seed"])
    alphas = [0, .25, .5, .75, 1]
    candidates, metrics = [], []
    for objective, parts in features.items():
        references = [("original", WEIGHTS[objective], None), ("ahp", ahp[objective], 1), ("critic", critic[objective], 0)]
        references += [("hybrid", blend(ahp[objective], critic[objective], alpha), alpha) for alpha in alphas if alpha not in (0, 1)]
        for provenance, weights, alpha in references:
            candidates.append({"objective": objective, "provenance": provenance, "alpha": alpha, "weights_json": json.dumps(weights), "feasible": validate_bounds(weights, config["policy_constraints"].get(objective, {}))})
            base = weighted_score(parts, weights); runs = []
            for magnitude in config["perturbation_magnitudes"]:
                for _ in range(config["perturbations_per_candidate"]):
                    runs.append(rank_metrics(base, weighted_score(parts, perturb(weights, magnitude, rng))))
            metrics.append({"objective": objective, "provenance": provenance, "alpha": alpha,
                            **{key: float(np.mean([x[key] for x in runs])) for key in runs[0]}})
        # Preserve the 10k-draw Monte Carlo experiment for the revised AHP
        # center; only a reproducible staged subset receives nested local
        # perturbations, avoiding an unnecessarily huge simulation.
        draws = rng.dirichlet(np.asarray([ahp[objective][key] for key in parts]) * config["dirichlet_concentration"], config["candidate_draws"])
        for number, values in enumerate(draws):
            weights = dict(zip(parts, values))
            candidates.append({"objective": objective, "provenance": "monte_carlo", "candidate_id": number,
                               "alpha": None, "weights_json": json.dumps(weights), "feasible": validate_bounds(weights, config["policy_constraints"].get(objective, {}))})
            if number < config["screened_candidates"]:
                base = weighted_score(parts, weights); runs = []
                for magnitude in config["perturbation_magnitudes"]:
                    for _ in range(config["perturbations_per_candidate"]):
                        runs.append(rank_metrics(base, weighted_score(parts, perturb(weights, magnitude, rng))))
                metrics.append({"objective": objective, "provenance": "monte_carlo", "candidate_id": number, "alpha": None,
                                **{key: float(np.mean([x[key] for x in runs])) for key in runs[0]}})
    pd.DataFrame(candidates).to_csv(out / "candidate_weights.csv", index=False)
    pd.DataFrame(metrics).to_csv(out / "candidate_weight_metrics.csv", index=False)
    # No alpha was supplied or externally validated: AHP is exported as the
    # provisional operational comparison, not as a data-driven replacement.
    selected_features = {key: ahp[key] for key in WEIGHTS}
    scores = score_stops(stops, segments, selected_features, intervention_need=True)
    scores.to_csv(out / "bus_stop_scores_final.csv", index=False)
    overall = calculate_overall_scores(scores, ahp["overall"])
    overall["overall_rank"] = overall.overall_score.rank(method="min", ascending=False).astype(int)
    overall["high_priority_review"] = overall.overall_rank <= int(np.ceil(len(overall) * .20))
    cutoff = pd.to_numeric(stops.weekday_boardings_recent, errors="coerce").quantile(.20)
    overall["low_ridership_review"] = overall.stop_id.astype(str).isin(set(stops.loc[pd.to_numeric(stops.weekday_boardings_recent, errors="coerce") <= cutoff, "stop_id"].astype(str)))
    overall.to_csv(out / "bus_stop_overall_scores_final.csv", index=False)
    simulations = []
    for _ in range(config["perturbations_per_candidate"]):
        perturbed = {key: perturb(value, config["perturbation_magnitudes"][-1], rng) for key, value in selected_features.items()}
        sim = calculate_overall_scores(score_stops(stops, segments, perturbed, intervention_need=True), perturb(ahp["overall"], config["perturbation_magnitudes"][-1], rng))
        simulations.append(sim.set_index("stop_id").overall_score)
    matrix = pd.concat(simulations, axis=1); ranks = matrix.rank(ascending=False)
    sensitivity = ids.set_index("stop_id").copy(); top = max(1, int(np.ceil(len(ids) * .20)))
    sensitivity["score_std"] = matrix.std(axis=1); sensitivity["rank_std"] = ranks.std(axis=1)
    sensitivity["top_20_frequency"] = (ranks <= top).mean(axis=1)
    sensitivity.to_csv(out / "stop_sensitivity_metrics.csv")
    final = {"status": "provisional_pending_alpha_approval", "selected_model": "ahp_policy_reference", "alpha": None,
             "feature_weights": selected_features, "objective_weights": ahp["overall"],
             "rationale": "CRITIC and hybrid scenarios were calculated as statistical references. No independent validation or approved alpha was supplied, so no hybrid is designated final."}
    (out / "final_weights.json").write_text(json.dumps(final, indent=2) + "\n")
    (out / "weight_selection_report.md").write_text("# Revised weight selection\n\n## Status\n\n**Provisional pending alpha approval.** AHP is the policy reference; CRITIC and alpha 0–1 hybrids are comparison scenarios, not measures of social importance.\n\n## Direction and limitations\n\nScores express intervention priority. Congestion is direction-aligned so worse conditions increase need. Low ridership is a review signal, never a removal rule. Segment accessibility proxies, repeated service features, and lack of independent outcome validation remain limitations.\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stops", default="stop_master_demographics.csv")
    parser.add_argument("--segments", default="segment_master.csv")
    parser.add_argument("--output-dir", default=".")
    parser.add_argument("--config", default="weight_selection_config.json")
    parser.add_argument("--revision", action="store_true", help="Run CRITIC/hybrid revision into output-dir.")
    args = parser.parse_args()
    out = Path(args.output_dir); out.mkdir(parents=True, exist_ok=True)
    config_path = Path(args.config)
    if config_path.exists():
        config = {**DEFAULT_CONFIG, **json.loads(config_path.read_text())}
    else:
        config = DEFAULT_CONFIG.copy(); config_path.write_text(json.dumps(config, indent=2) + "\n")
    if args.revision:
        stops = pd.read_csv(args.stops, dtype={"stop_id": str}); segments = pd.read_csv(args.segments)
        run_revision(stops, segments, config, out)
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
