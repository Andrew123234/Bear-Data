"""Build the Kaggle verification ZIP without copying raw or supplied inputs.

Example:
python3 scripts/build_verification_package.py \
  --team-name 'Example Team' --email team@example.org \
  --prediction /path/to/exact_kaggle_submission.csv \
  --submission-reference 'Kaggle submission ID 123456' \
  --withheld-disclosure 'No team member viewed or used withheld test answers.'
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission_packages"

# These are the current, final artifacts. Historical scoring revisions, legacy
# demos, archives, raw data, virtual environments and notebook checkpoints are
# intentionally excluded.
FILES = [
    "submission/Bear Data README.md",
    "submission/report-requirements.txt",
    "outputs/bus_stop_decisions_enriched.csv",
    "outputs/optimization/congestion_aware/consolidation_field_review.csv",
    "outputs/optimization/wider_impact/blocks.csv",
    "outputs/optimization/wider_impact/stops.csv",
    "outputs/optimization/wider_impact/map.html",
    "outputs/optimization/final_plan/final_implementation_summary.html",
    "README.md",
    "submission/requirements.txt",
    "submission/REPRODUCIBILITY.md",
    "submission/PIPELINE.md",
    "tempe_bus_stops_eda.ipynb",
    "outputs/README.md",
    "outputs/optimization/optimization_evaluation.ipynb",
    "outputs/priority_thirds/optimization_results.ipynb",
    "outputs/stop_master_demographics.csv",
    "outputs/segment_master.csv",
    "outputs/tempe_area_block_groups_acs_2024.csv",
    "outputs/join_report.csv",
    "outputs/demographic_join_report.csv",
    "outputs/weight_revision/v2/final_weights.json",
    "outputs/weight_revision/v2/run_config.json",
    "outputs/weight_revision/v2/weight_selection_report.md",
    "outputs/weight_revision/v2/bus_stop_overall_scores_final.csv",
    "outputs/weight_revision/v2/stop_sensitivity_metrics.csv",
    "outputs/priority_thirds/bus_stop_priority_thirds.csv",
    "outputs/priority_thirds/thirds_summary.csv",
    "outputs/priority_thirds/thirds_anova.csv",
    "outputs/priority_thirds/thirds_manova.csv",
    "outputs/priority_thirds/thirds_pairwise.csv",
    "outputs/priority_thirds/thirds_comparison.png",
    "outputs/optimization/access_map/README.md",
    "outputs/optimization/access_map/boarding_points.geojson",
    "outputs/optimization/access_map/proposed_pairs.csv",
    "outputs/optimization/access_map/newly_reached_blocks.csv",
    "outputs/optimization/access_map/joint_hotspots.csv",
    "outputs/optimization/access_map/tempe_access.png",
    "outputs/optimization/access_map/tempe_access.html",
    "outputs/optimization/expanded_50/README.md",
    "outputs/optimization/expanded_50/scenarios.csv",
    "outputs/optimization/expanded_50/sensitivity.csv",
    "outputs/optimization/expanded_50/shortlist.csv",
    "outputs/optimization/expanded_50/locations.csv",
    "outputs/optimization/expanded_50/decisions.csv",
    "outputs/optimization/expanded_50/comparison.png",
    "outputs/optimization/expanded_50/map.html",
    "outputs/optimization/expanded_50/sites.geojson",
    "outputs/optimization/final_comparison/README.md",
    "outputs/optimization/final_comparison/scenario_comparison.csv",
    "outputs/optimization/consolidation_screen/README.md",
    "outputs/optimization/consolidation_screen/consolidation_field_review.csv",
    "outputs/optimization/congestion_aware/README.md",
    "outputs/optimization/congestion_aware/stop_addition_interventions.csv",
    "outputs/optimization/congestion_aware/reliability_corridors.csv",
    "outputs/optimization/congestion_aware/stop_addition_interventions.geojson",
    "outputs/optimization/congestion_aware/reliability_corridors.geojson",
    "outputs/optimization/final_plan/README.md",
    "outputs/optimization/final_plan/final_intervention_plan.csv",
    "outputs/optimization/final_plan/before_after_summary.csv",
    "outputs/optimization/final_plan/specific_stop_changes.csv",
    "outputs/optimization/final_plan/maximum_access_stop_predictions.csv",
    "outputs/optimization/final_plan/combined_service_stop_predictions.csv",
    "outputs/optimization/final_plan/stop_removal_prediction.csv",
    "outputs/optimization/final_plan/final_implementation_summary.ipynb",
    "outputs/optimization/wider_impact/README.md",
    "outputs/optimization/wider_impact/models.csv",
    "outputs/optimization/wider_impact/portfolios.csv",
    "outputs/optimization/wider_impact/projects.csv",
    "outputs/optimization/wider_impact/trips.csv",
    "outputs/optimization/wider_impact/wait_comparison.csv",
    "outputs/optimization/wider_impact/thresholds.csv",
    "outputs/optimization/wider_impact/areas.csv",
    "outputs/optimization/wider_impact/reach.png",
    "outputs/optimization/wider_impact/targets.png",
    "submission/FINAL_RESULTS.md",
]

GLOBS = ["outputs/src/*.py", "outputs/tests/*.py", "outputs/config/*.json", "scripts/*.py"]


def safe_name(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("_.")
    if not value:
        raise ValueError("Team name must contain letters or numbers")
    return value


def copy(source: Path, destination: Path) -> None:
    target = destination / source.relative_to(ROOT)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def readme(args: argparse.Namespace, csv_name: str) -> str:
    return f"""# Kaggle verification package

## Submission identity

- Team: {args.team_name}
- Contact: {args.email}
- Exact prediction CSV: `predictions/{csv_name}`
- Prediction SHA-256: {hashlib.sha256(Path(args.prediction).read_bytes()).hexdigest()}
- Kaggle submission reference: {args.submission_reference}
- Kaggle submission time: {args.submission_time or 'not supplied'}

## Contents and run order

1. `tempe_bus_stops_eda.ipynb` creates the core Tempe stop and segment tables.
2. `scripts/build_demographic_join.py` builds ACS/TIGER demographic joins after its external inputs are supplied.
3. The `outputs/src/` modules produce scoring, access mapping, 50-stop screening, and wider service results. Start with `outputs/optimization/optimization_evaluation.ipynb` for the executed final analysis.
4. `outputs/tests/` contains checks for scoring, equity, optimization and service accounting.
5. `predictions/{csv_name}` is byte-for-byte copied from the user-supplied file passed to the package builder; it is the exact CSV submitted to Kaggle.

## Reproduction status

The submitted prediction CSV is preserved exactly; its SHA-256 is recorded above. Full reruns require the raw source inputs, which are intentionally excluded from this ZIP and repository: Valley Metro GTFS and permissioned route/arrival data, Tempe ridership and traffic files, MAG reliability data, Census/TIGER downloads, and OpenStreetMap extracts. See `submission/REPRODUCIBILITY.md` for the complete run order and limitations. A licensed Gurobi environment is required for optimization reruns.

## Software and settings

- Python 3.12 used for the project.
- Exact packages: see `submission/requirements.txt`.
- Weight sensitivity seed: 20261217; optimization seed: 20261218; wider-impact draws: 1,000. See `outputs/config/` and `outputs/weight_revision/v2/run_config.json` for settings.

## External data disclosures

- Valley Metro GTFS schedules/stops and permissioned route/arrival data.
- MAG travel-time reliability data.
- City of Tempe traffic counts and boundary data.
- U.S. Census 2020 blocks and 2024 ACS 5-year block-group data with 2024 TIGER/Line geography.
- OpenStreetMap pedestrian-network data.

No passwords, API tokens, installed software, or copies of supplied competition data are included.

## Withheld-answer disclosure

{args.withheld_disclosure}

## Limitations

The project estimates walking access and scheduled service effects. It does not claim observed changes in roadway congestion, vehicle trips, carbon emissions, or actual post-implementation ridership.
"""


def build(args: argparse.Namespace) -> Path:
    prediction = Path(args.prediction).expanduser().resolve()
    if not prediction.is_file() or prediction.suffix.lower() != ".csv":
        raise ValueError("--prediction must be an existing CSV file")
    missing = [path for path in FILES if not (ROOT / path).is_file()]
    if missing:
        raise FileNotFoundError("Required final artifact missing: " + ", ".join(missing))
    team = safe_name(args.team_name)
    OUT.mkdir(exist_ok=True)
    archive = OUT / f"{team}_Code.zip"
    with tempfile.TemporaryDirectory(prefix="kaggle_verification_") as temporary:
        stage = Path(temporary) / f"{team}_Code"
        stage.mkdir()
        for item in FILES:
            copy(ROOT / item, stage)
        for pattern in GLOBS:
            for source in ROOT.glob(pattern):
                copy(source, stage)
        prediction_dir = stage / "predictions"
        prediction_dir.mkdir()
        shutil.copy2(prediction, prediction_dir / prediction.name)
        (stage / "README.md").write_text(readme(args, prediction.name))
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for source in sorted(stage.rglob("*")):
                if source.is_file():
                    zf.write(source, source.relative_to(stage.parent))
    if archive.stat().st_size > 50 * 1024 * 1024:
        archive.unlink()
        raise ValueError("Package exceeds the 50 MB limit; ZIP was removed")
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--team-name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--prediction", required=True)
    parser.add_argument("--submission-reference", required=True)
    parser.add_argument("--submission-time")
    parser.add_argument("--withheld-disclosure", required=True)
    args = parser.parse_args()
    print(build(args))


if __name__ == "__main__":
    main()
