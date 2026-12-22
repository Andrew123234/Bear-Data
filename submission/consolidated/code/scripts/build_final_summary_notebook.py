"""Generate an editable, executed-ready final implementation summary notebook."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "optimization" / "final_plan"


def markdown(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text}


def code(text):
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": text}


def build():
    nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"}}, "cells": [
        markdown("# Tempe Bus Access, Reliability and Equity Plan\n\nThis final notebook summarizes the modeled implementation plan. All access, walk and wait figures are planning estimates; they are not observed rider, vehicle-congestion, or carbon outcomes."),
        code("import os\nfrom pathlib import Path\nimport pandas as pd\nimport matplotlib.pyplot as plt\n\n# Works from either the main repository or submission/consolidated. PWD remains\n# usable if an editor kernel was started before a staging-folder refresh.\nstart = Path(os.environ.get('PWD', '.')).expanduser().resolve()\nfor root in (start, *start.parents):\n    if (root / 'outputs').is_dir():\n        plan_dir = root / 'outputs' / 'optimization' / 'final_plan'\n        comparison_path = root / 'outputs' / 'optimization' / 'final_comparison' / 'scenario_comparison.csv'\n        curve_path = root / 'outputs' / 'optimization' / 'expanded_50' / 'sensitivity.csv'\n        break\n    if (root / 'data' / 'before_after_summary.csv').is_file():\n        plan_dir = root / 'data'\n        comparison_path = root / 'data' / 'scenario_comparison.csv'\n        curve_path = root / 'data' / 'access_diminishing_returns.csv'\n        break\nelse:\n    raise FileNotFoundError('Open this notebook from the repository or submission/consolidated folder.')\ncomparison = pd.read_csv(comparison_path)\nplan = pd.read_csv(plan_dir / 'final_intervention_plan.csv')\nbefore_after = pd.read_csv(plan_dir / 'before_after_summary.csv')\nstop_changes = pd.read_csv(plan_dir / 'specific_stop_changes.csv')\ncurve = pd.read_csv(curve_path)\ncurve = curve[curve.policy.eq('access_only')].sort_values('projects').drop_duplicates('projects')\nbefore_after"),
        markdown("## Implementation-plan actions\n\nThe table combines new stop groups, reliability corridors, and the consolidation field-review candidate. It does not authorize construction or closure."),
        code("plan.groupby(['entity_type', 'priority']).size().rename('actions').reset_index()"),
        code("plan[plan.entity_type.eq('stop addition group')][['entity_id','location','routes','priority','benefit_type','beneficiaries','related_road','high_delay_segment','recommended_action']]"),
        markdown("## Specific stops in both final alternatives\n\nThe **maximum-access plan** contains 12 new boarding positions. The **combined reserve plan** contains 9 new boarding positions plus 9 added trips. These are proposed additions pending field verification—not existing stop closures. The final row is a consolidation field-review item, so it remains in service unless all required checks pass."),
        code("stop_changes"),
        markdown("## Access diminishing returns"),
        code("curve[['projects','gain','weighted','population']].rename(columns={'projects':'added_stops','gain':'new_first_access_residents','weighted':'equity_weighted_access','population':'population_access_share'})"),
        code("fig, ax = plt.subplots(figsize=(8, 4.5))\nax.plot(curve.projects, curve.gain, marker='o', color='#1264c4')\nax.axvline(10, color='#cc5217', linestyle='--', label='10-stop practical elbow')\nax.axvline(12, color='#007872', linestyle='--', label='12-stop first-access saturation')\nax.set(xlabel='Added stops', ylabel='Residents gaining first-time access', title='Diminishing returns in first-time bus access')\nax.legend(); ax.grid(alpha=.25); plt.show()"),
        markdown("## Scenario comparison\n\nBlank fields mean the relevant model did not estimate that metric. Road congestion change is intentionally not modeled."),
        code("comparison"),
        markdown("## Before versus after: recommended reserve plan\n\nThis is one direct comparison: existing service versus the recommended plan of 9 new stops and 9 added trips. Every row uses the same plan, so there are no mixed-scenario blanks. **Bus operating time** is the added weekday service requirement; the model does not estimate total passenger time spent onboard across Tempe."),
        code("before_after"),
        code("access = before_after.iloc[:2].copy()\nwait = before_after.loc[before_after.metric.eq('Average scheduled wait')].iloc[0]\noperating = before_after.loc[before_after.metric.eq('Additional weekday bus operating time')].iloc[0]\nfig, axes = plt.subplots(1, 3, figsize=(14, 4.2))\naxes[0].bar(['Existing', 'Recommended'], access.iloc[0][['before', 'after']], color=['#777777', '#007872'])\naxes[0].set(title='Residents within 400 m of service', ylabel='Residents')\naxes[1].bar(['Before', 'After'], [wait['before'], wait['after']], color=['#777777', '#1264c4'])\naxes[1].set(title='Scheduled wait for affected areas', ylabel='Minutes')\naxes[2].bar(['Existing', 'Recommended'], [operating['before'], operating['after']], color=['#777777', '#cc5217'])\naxes[2].set(title='Additional weekday bus operating time', ylabel='Bus-minutes')\nfor ax in axes: ax.grid(axis='y', alpha=.2)\nplt.tight_layout(); plt.show()"),
        code("plot = comparison.dropna(subset=['first_access_residents']).copy()\nfig, ax = plt.subplots(figsize=(10, 4.8))\nax.bar(plot.scenario, plot.first_access_residents, color='#007872')\nax.set(ylabel='Residents gaining first-time access', title='First-access benefit by scenario')\nax.tick_params(axis='x', rotation=25); plt.tight_layout(); plt.show()"),
        markdown("## Corridor reliability and stop-spacing action"),
        code("corridors = plan[plan.entity_type.eq('reliability corridor segment')]\nreview = plan[plan.entity_type.eq('consolidation field-review stop')]\nprint(f'High-delay reliability-corridor segments: {len(corridors)}')\nprint(f'Protected consolidation field-review stops: {len(review)}')\nreview[['location','compatible_alternative','current_boardings','recommended_action']]"),
        markdown("## Final recommendation\n\n1. Build or field-review the six access-gap stop groups first.\n2. Defer convenience-only additions on high-delay corridors; pursue transit signal priority, queue jumps, peak bus lanes, schedule review, and stop-spacing review.\n3. Treat the Hardy Dr & 23rd St item as a field-review consolidation candidate only.\n4. Do not claim reduced road congestion, emissions, or actual ridership without implementation and before/after measurement."),
    ]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "final_implementation_summary.ipynb").write_text(json.dumps(nb, indent=1))


if __name__ == "__main__":
    build()
