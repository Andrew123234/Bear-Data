"""Rebuild the Tempe review package from saved model outputs."""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
PLAN = Path("outputs/optimization/final_plan/final_implementation_summary.ipynb")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replace", action="store_true",
                        help="Replace submission/finalized files and output instead of creating review-copy")
    args = parser.parse_args()
    destination = ROOT / ("submission/finalized files and output" if args.replace else "review-copy")
    if destination.exists() and not args.replace:
        sys.exit("Move or rename review-copy before rerunning to preserve your previous report.")
    packages = ["numpy", "pandas", "scipy", "matplotlib", "nbconvert", "ipykernel"]
    missing = [name for name in packages if importlib.util.find_spec(name) is None]
    if missing:
        sys.exit("Missing " + ", ".join(missing) +
                 ". Install submission/report-requirements.txt with this Python first.")

    def run(*command):
        print("\nRunning", *command, flush=True)
        subprocess.run([sys.executable, *command], cwd=ROOT, check=True)

    # Reuse the saved optimization scenarios and map layers so no solver is needed.
    run("outputs/src/compare_final_scenarios.py")
    run("outputs/src/final_intervention_plan.py")
    run("scripts/generate_stop_decisions.py", "--output", "outputs/bus_stop_decisions.csv")
    run("scripts/enrich_stop_decisions.py")
    run("scripts/build_final_summary_notebook.py")
    run("-m", "nbconvert", "--execute", "--inplace", "--ExecutePreprocessor.timeout=180", str(PLAN))
    notebook = json.loads((ROOT / PLAN).read_text(encoding="utf-8"))
    outputs = [item.get("data", {}) for cell in notebook["cells"] for item in cell.get("outputs", [])]
    if sum("image/png" in item for item in outputs) != 7 or sum(
        "<iframe" in "".join(item.get("text/html", [])) for item in outputs
    ) != 3:
        sys.exit("Expected seven PNGs and three interactive maps. Check the notebook outputs.")
    run("-m", "nbconvert", "--to", "html", str(PLAN))
    options = ["--replace"] if args.replace else ["--destination", str(destination)]
    run("scripts/stage_final_artifacts.py", *options)
    print("Report ready. Open", destination / "final_implementation" / PLAN.with_suffix(".html").name)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f"Stopped at {error.cmd[1:]}. Check the error above before retrying.")
