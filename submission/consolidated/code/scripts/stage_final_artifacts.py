"""Create a curated, non-destructive final-project folder.

The original analysis stays untouched. This script creates a compact delivery
layout with canonical merged tables; it intentionally does not merge tables at
different grains, such as stop candidates and scheduled trips.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd

from build_verification_package import FILES, GLOBS, ROOT


DEFAULT = ROOT / "submission" / "consolidated"


def copy(source: Path, destination: Path, relative: Path) -> None:
    target = destination / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def write_data(destination: Path) -> None:
    data = destination / "data"
    data.mkdir()
    stops = pd.read_csv(ROOT / "outputs/stop_master_demographics.csv")
    scores = pd.read_csv(ROOT / "outputs/weight_revision/v2/bus_stop_overall_scores_final.csv")
    sensitivity = pd.read_csv(ROOT / "outputs/weight_revision/v2/stop_sensitivity_metrics.csv")
    priorities = stops.merge(scores.drop(columns="stop_name"), on="stop_id", validate="1:1")
    priorities = priorities.merge(
        sensitivity.drop(columns="stop_name"), on="stop_id", validate="1:1"
    )
    priorities.to_csv(data / "stop_priorities.csv", index=False)
    # Preserve the cleaned source tables separately from the merged priority
    # table so reviewers can trace the downstream results to their inputs.
    shutil.copy2(ROOT / "outputs/stop_master_demographics.csv", data / "cleaned_stop_master_demographics.csv")
    shutil.copy2(ROOT / "outputs/segment_master.csv", data / "road_segments.csv")
    shutil.copy2(ROOT / "outputs/tempe_area_block_groups_acs_2024.csv", data / "acs_block_groups.csv")
    shutil.copy2(ROOT / "outputs/optimization/expanded_50/shortlist.csv", data / "stop_addition_candidates.csv")
    pd.read_csv(ROOT / "outputs/optimization/expanded_50/scenarios.csv").to_csv(
        data / "access_scenarios.csv", index=False
    )
    curve = pd.read_csv(ROOT / "outputs/optimization/expanded_50/sensitivity.csv")
    curve = curve[curve.policy.eq("access_only")].sort_values("projects")
    curve = curve.drop_duplicates("projects", keep="first").copy()
    curve["marginal_new_access"] = curve.gain.diff().fillna(curve.gain)
    curve.to_csv(data / "access_diminishing_returns.csv", index=False)
    models = pd.read_csv(ROOT / "outputs/optimization/wider_impact/models.csv")
    models.insert(0, "scenario_type", "model")
    models.insert(1, "scenario_name", models.model + " / " + models.cap.astype(str) + " minutes")
    portfolios = pd.read_csv(ROOT / "outputs/optimization/wider_impact/portfolios.csv")
    portfolios.insert(0, "scenario_type", "portfolio")
    portfolios.insert(1, "scenario_name", portfolios.plan)
    pd.concat([models, portfolios], ignore_index=True, sort=False).to_csv(
        data / "service_scenarios.csv", index=False
    )
    for name, source in {
        "service_projects.csv": "outputs/optimization/wider_impact/projects.csv",
        "service_trips.csv": "outputs/optimization/wider_impact/trips.csv",
        "data_join_quality.csv": "outputs/join_report.csv",
        "demographic_join_quality.csv": "outputs/demographic_join_report.csv",
        "scenario_comparison.csv": "outputs/optimization/final_comparison/scenario_comparison.csv",
        "consolidation_field_review.csv": "outputs/optimization/consolidation_screen/consolidation_field_review.csv",
        "stop_addition_interventions.csv": "outputs/optimization/congestion_aware/stop_addition_interventions.csv",
        "reliability_corridors.csv": "outputs/optimization/congestion_aware/reliability_corridors.csv",
        "final_intervention_plan.csv": "outputs/optimization/final_plan/final_intervention_plan.csv",
        "before_after_summary.csv": "outputs/optimization/final_plan/before_after_summary.csv",
        "specific_stop_changes.csv": "outputs/optimization/final_plan/specific_stop_changes.csv",
        "maximum_access_stop_predictions.csv": "outputs/optimization/final_plan/maximum_access_stop_predictions.csv",
        "combined_service_stop_predictions.csv": "outputs/optimization/final_plan/combined_service_stop_predictions.csv",
        "stop_removal_prediction.csv": "outputs/optimization/final_plan/stop_removal_prediction.csv",
    }.items():
        shutil.copy2(ROOT / source, data / name)


def include_rebuild_inputs(destination: Path) -> None:
    # Reuse byte-identical review files even when their display names differ.
    def digest(path):
        return hashlib.sha256(path.read_bytes()).digest()

    available = {digest(path): path for path in sorted(destination.rglob("*")) if path.is_file()}
    sources = {ROOT / name for name in FILES}
    sources.update(path for pattern in GLOBS for path in ROOT.glob(pattern))
    layout = {}
    for source in sorted(sources):
        relative = source.relative_to(ROOT)
        key = digest(source)
        if key not in available:
            target = Path("rebuild") / relative
            copy(source, destination, target)
            available[key] = destination / target
        layout[relative.as_posix()] = available[key].relative_to(destination).as_posix()
    (destination / "layout.json").write_text(json.dumps(layout, indent=2), encoding="utf-8")


def write_manifest(destination: Path) -> None:
    with (destination / "MANIFEST.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["path", "bytes"])
        for source in sorted(destination.rglob("*")):
            if source.is_file() and source.name != "MANIFEST.csv":
                writer.writerow([source.relative_to(destination).as_posix(), source.stat().st_size])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=DEFAULT)
    parser.add_argument("--replace", action="store_true", help="replace only the default staging folder")
    args = parser.parse_args()
    destination = args.destination.resolve()
    if destination.exists():
        if not args.replace:
            raise FileExistsError(f"{destination} already exists; use --replace after review")
        if destination != DEFAULT.resolve():
            raise ValueError("--replace is allowed only for the default consolidated folder")
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    for source in sorted((ROOT / "outputs/src").glob("*.py")):
        copy(source, destination, Path("code") / source.name)
    for source in sorted((ROOT / "scripts").glob("*.py")):
        copy(source, destination, Path("code/scripts") / source.name)
    for source in sorted((ROOT / "outputs/tests").glob("*.py")):
        copy(source, destination, Path("tests") / source.name)
    for source in sorted((ROOT / "outputs/config").glob("*.json")):
        copy(source, destination, Path("config") / source.name)
    for source in [
        ROOT / "tempe_bus_stops_eda.ipynb",
        ROOT / "outputs/optimization/optimization_evaluation.ipynb",
        ROOT / "outputs/priority_thirds/optimization_results.ipynb",
        ROOT / "outputs/optimization/final_plan/final_implementation_summary.ipynb",
    ]:
        copy(source, destination, Path("notebooks") / source.name)
    for source, name in [
        (ROOT / "submission/FINAL_RESULTS.md", "final_results.md"),
        (ROOT / "outputs/optimization/access_map/README.md", "access_map.md"),
        (ROOT / "outputs/optimization/expanded_50/README.md", "expanded_50.md"),
        (ROOT / "outputs/optimization/wider_impact/README.md", "wider_impact.md"),
        (ROOT / "outputs/optimization/final_plan/README.md", "final_plan.md"),
        (ROOT / "submission/REPRODUCIBILITY.md", "reproducibility.md"),
        (ROOT / "README.md", "project.md"),
        (ROOT / "submission/report-requirements.txt", "report-requirements.txt"),
        (ROOT / "submission/requirements.txt", "requirements.txt"),
    ]:
        copy(source, destination, Path("docs") / name)
    guide = (ROOT / "submission/Bear Data README.md").read_text(encoding="utf-8")
    guide = guide.replace("(consolidated/", "(../").replace("(PIPELINE.md)", "(pipeline.md)")
    guide = guide.replace("(REPRODUCIBILITY.md)", "(reproducibility.md)")
    (destination / "docs/Bear Data README.md").write_text(guide, encoding="utf-8")
    pipeline = (ROOT / "submission/PIPELINE.md").read_text(encoding="utf-8")
    pipeline = pipeline.replace("(../README.md)", "(project.md)").replace(
        "(../outputs/optimization/access_map/README.md)", "(access_map.md)"
    )
    (destination / "docs/pipeline.md").write_text(pipeline, encoding="utf-8")
    for source in [
        ROOT / "outputs/optimization/access_map/tempe_access.png",
        ROOT / "outputs/optimization/access_map/tempe_access.html",
        ROOT / "outputs/optimization/expanded_50/comparison.png",
        ROOT / "outputs/optimization/expanded_50/map.html",
        ROOT / "outputs/optimization/final_plan/final_implementation_summary.html",
        ROOT / "outputs/optimization/expanded_50/sites.geojson",
        ROOT / "outputs/optimization/wider_impact/reach.png",
        ROOT / "outputs/optimization/wider_impact/targets.png",
        ROOT / "outputs/optimization/congestion_aware/stop_addition_interventions.geojson",
        ROOT / "outputs/optimization/congestion_aware/reliability_corridors.geojson",
    ]:
        copy(source, destination, Path("final_implementation") / source.name)
    copy(ROOT / "outputs/optimization/wider_impact/map.html", destination, Path("final_implementation/reserve_map.html"))
    write_data(destination)
    copy(ROOT / "outputs/bus_stop_decisions_enriched.csv", destination, Path("data/bus_stop_decisions_enriched.csv"))
    (destination / "README.md").write_text(
        "# Consolidated final project\n\n"
        "Start with the [beginner guide](docs/Bear%20Data%20README.md). You can read this copy directly. Running the scripts requires the full repository.\n\n"
        "Open the [HTML summary](final_implementation/final_implementation_summary.html) in a browser or the [notebook](notebooks/final_implementation_summary.ipynb) in Jupyter. Maps need internet access. PNGs work offline.\n\n"
        "Filter [stop benefits](data/bus_stop_decisions_enriched.csv) by action. Count paired directions once per group. Follow the [pipeline](docs/pipeline.md) from the full repository root to rebuild and validate the plan.\n\n"
        "`code/` contains editable Python; `data/` contains canonical final CSVs; "
        "`final_implementation/` contains the browser summary, maps, figures and GIS layers; `notebooks/`, `tests/`, `config/`, "
        "and `docs/` support reproduction. Raw/supplied data, historical duplicate "
        "revisions, legacy demos, archives, credentials and local environments are excluded.\n\n"
        "The Kaggle prediction CSV is not in this repository. Add the exact submitted "
        "file only when building the verification ZIP with `code/scripts/build_verification_package.py`.\n"
    )
    include_rebuild_inputs(destination)
    write_manifest(destination)
    print(destination)


if __name__ == "__main__":
    main()
