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
        code("from pathlib import Path\nimport pandas as pd\nimport matplotlib.pyplot as plt\n\n# Use the closest project folder to avoid mixing staged and working data.\nstart = Path.cwd().resolve()\nfor root in (start, *start.parents):\n    if (root / 'outputs').is_dir():\n        plan_dir = root / 'outputs' / 'optimization' / 'final_plan'\n        comparison_path = root / 'outputs' / 'optimization' / 'final_comparison' / 'scenario_comparison.csv'\n        curve_path = root / 'outputs' / 'optimization' / 'expanded_50' / 'sensitivity.csv'\n        break\n    if (root / 'data' / 'before_after_summary.csv').is_file():\n        plan_dir = root / 'data'\n        comparison_path = root / 'data' / 'scenario_comparison.csv'\n        curve_path = root / 'data' / 'access_diminishing_returns.csv'\n        break\nelse:\n    raise FileNotFoundError('Open this notebook from the repository or submission/finalized files and output folder.')\ncomparison = pd.read_csv(comparison_path)\nplan = pd.read_csv(plan_dir / 'final_intervention_plan.csv')\nbefore_after = pd.read_csv(plan_dir / 'before_after_summary.csv')\nstop_changes = pd.read_csv(plan_dir / 'specific_stop_changes.csv')\ncurve = pd.read_csv(curve_path)\ncurve = curve[curve.policy.eq('access_only')].sort_values('projects').drop_duplicates('projects')\nbefore_after"),
        markdown("## Implementation-plan actions\n\nThe table combines new stop groups, reliability corridors, and the consolidation field-review candidate. It does not authorize construction or closure."),
        code("plan.groupby(['entity_type', 'priority']).size().rename('actions').reset_index()"),
        code("plan[plan.entity_type.eq('stop addition group')][['entity_id','location','routes','priority','benefit_type','beneficiaries','related_road','high_delay_segment','recommended_action']]"),
        markdown("## Specific stops in both final alternatives\n\nThe **maximum-access plan** contains 12 new boarding positions. The **combined reserve plan** contains 9 new boarding positions plus 9 added trips. These are proposed additions pending field verification—not existing stop closures. The final row is a consolidation field-review item, so it remains in service unless all required checks pass."),
        markdown("Each direction shares the group estimate. Screening counts a walk reduction of at least 25 m in either direction. Reserve columns credit each block to one selected project. First access and walk gains can overlap. Blank cells indicate measures outside that scenario."),
        code("""# Compare unique groups against the portfolio, never sum both boarding directions.
reserve = stop_changes[stop_changes.plan_option.str.startswith('Combined')]
groups = reserve.drop_duplicates('group')
summary = comparison.loc[comparison.scenario.eq('Reserve combined plan')].iloc[0]
assert reserve.site.nunique() == summary.added_stops
assert groups.reserve_first_access_group.sum() == summary.first_access_residents
assert groups.reserve_walk_gain_group.sum() == summary.shorter_walk_residents
assert (before_after.after - before_after.before - before_after.change).abs().max() < 1e-8
display(stop_changes[['site','nearby_streets','direction_id','new_residents_group','closer_group',
                      'reserve_first_access_group','reserve_walk_gain_group','explanation']]
        .fillna('').style.hide(axis='index').set_properties(**{'text-align':'left','vertical-align':'top'}))"""),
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
        markdown("## Interactive maps and figures\n\nOpen in a trusted notebook with internet access for map tiles and scripts. The PNGs remain available offline."),
        code("""from html import escape
from IPython.display import HTML, Image, display

assets = plan_dir.parent / 'final_implementation'
def show_map(title, source, staged_name):
    path = assets / staged_name if assets.is_dir() else plan_dir.parent / source
    page = escape(path.read_text(encoding='utf-8'), quote=True)
    display(HTML(f'<h3>{title}</h3><iframe title="{title}" width="100%" height="560" srcdoc="{page}"></iframe>'))

def show_png(source):
    path = assets / Path(source).name if assets.is_dir() else plan_dir.parent / source
    display(Image(filename=str(path), width=950))

show_map('Existing access', 'access_map/tempe_access.html', 'tempe_access.html')
show_png('access_map/tempe_access.png')"""),
        code("""show_map('Screened boarding positions', 'expanded_50/map.html', 'map.html')
show_png('expanded_50/comparison.png')"""),
        code("""show_map('Reserve service plan', 'wider_impact/map.html', 'reserve_map.html')
show_png('wider_impact/reach.png')
show_png('wider_impact/targets.png')"""),
        markdown("## Final recommendation\n\n1. Field-check the six reserve groups. Three extend first access and three improve walking access.\n2. Defer convenience-only additions on high-delay corridors; pursue transit signal priority, queue jumps, peak bus lanes, schedule review, and stop-spacing review.\n3. Treat the Hardy Dr & 23rd St item as a field-review consolidation candidate only.\n4. Do not claim reduced road congestion, emissions, or actual ridership without implementation and before/after measurement."),
    ]}
    for index, cell in enumerate(nb["cells"]):
        cell["id"] = f"summary-{index}"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "final_implementation_summary.ipynb").write_text(json.dumps(nb, indent=1))


if __name__ == "__main__":
    build()
