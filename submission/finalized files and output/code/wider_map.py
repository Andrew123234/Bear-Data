"""Visual comparison of estimated opportunities; no rider counts inferred."""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from html import escape
import folium as fl
import json
import shapely as sh
from wider_service import OUT, ROOT, MAP


def draw(results):
    b = results["blocks"]
    trips = results["trips"]
    sites = results["stops"]
    shapes = json.loads((OUT / "route_shapes.json").read_text())
    border = json.loads((MAP / "map_geometry.json").read_text())["boundary"]
    colors = ["#007b70", "#b05c0a", "#4f50a1"]
    groups = [
        ("First access", b[b.first_access]),
        ("Shorter walk", b[b.qualifies & ~b.first_access & ~b.wait_gain]),
        ("Shorter scheduled wait", b[b.wait_gain & ~b.first_access]),
    ]
    assert (
        sum(x.population.sum() for label, x in groups)
        == b.loc[b.qualifies, "population"].sum()
    )
    m = fl.Map(
        location=[33.39, -111.94],
        zoom_start=12,
        tiles="OpenStreetMap",
        control_scale=True,
        prefer_canvas=True,
    )
    fl.GeoJson(
        border,
        name="Tempe",
        style_function=lambda x: dict(fillOpacity=0, weight=1, color="#3d505f"),
    ).add_to(m)
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 7), layout="constrained")
    roads = sh.from_wkt(
        pd.read_csv(ROOT / "segment_master.csv").geometry_wkt.dropna().to_numpy()
    )
    ax.add_collection(
        LineCollection(
            [
                np.array(l.coords)
                for l in sh.get_parts(roads)
                if l.geom_type == "LineString"
            ],
            colors="#dadee2",
            lw=0.65,
        )
    )
    for poly in sh.get_parts(sh.geometry.shape(border)):
        ax.plot(*poly.exterior.xy, color="#b1bcc5", lw=0.7)
    for key, frame in trips.groupby("route"):
        layer = fl.FeatureGroup(name=f"Extra trips • {key}").add_to(m)
        for shape in frame["shape"].unique():
            path = shapes[shape]
            fl.PolyLine(
                path,
                color="#493d88",
                weight=3,
                tooltip=f"Route {key} • scheduled pattern {shape}",
            ).add_to(layer)
            ax.plot(*np.array(path).T[::-1], color="#8781bd", lw=1.3)
    for (label, points), color in zip(groups, colors):
        layer = fl.FeatureGroup(name=label).add_to(m)
        for r in points.itertuples():
            unit = "min" if r.wait_gain else "m"
            origin = (
                f"{r.before:.1f}"
                if r.wait_gain
                else (
                    "400+ or unlinked" if r.first_access else f"{r.before:.0f} capped"
                )
            )
            detail = f"<b>{label}</b><br>Block {r.block_id} · {r.population} residents<br>{r.action} · {r.period}<br>{origin} to {r.after:.1f} {unit}<br>Opportunity only, not measured use"
            fl.CircleMarker(
                [r.lat, r.lon],
                radius=4 + min(8, np.sqrt(r.population) / 4),
                color="white",
                weight=1,
                fill=True,
                fill_color=color,
                fill_opacity=0.85,
                tooltip=detail,
            ).add_to(layer)
        ax.scatter(
            points.lon,
            points.lat,
            s=16 + points.population * 0.1,
            color=color,
            ec="white",
            lw=0.45,
            label=f"{label}   {points.population.sum():,}",
            zorder=3,
        )
    pins = fl.FeatureGroup(name="Proposed stop sites").add_to(m)
    for r in sites.itertuples():
        fl.Marker(
            [r.lat, r.lon],
            tooltip=f"{r.site} · {escape(r.nearby_streets)}",
            popup=f"Route {r.route}, direction {r.direction_id} • field review required",
        ).add_to(pins)
    ax.scatter(
        sites.lon,
        sites.lat,
        marker="^",
        color="#182d42",
        s=39,
        label="Proposed boarding points",
        zorder=4,
    )
    fl.LayerControl().add_to(m)
    legend = "<br>".join(
        f'<b style="color:{c}">● {label}</b> · {len(points)} blocks'
        for (label, points), c in zip(groups, colors)
    )
    m.get_root().html.add_child(
        fl.Element(
            f'<div style="position:fixed;z-index:999;left:12px;bottom:28px;padding:12px;max-width:290px;background:white;font:13px/1.6 Arial"><b>Tempe • service pilot</b><br>{legend}<br>Blue pins: new stops. Purple lines: added trips.<br>Dots represent 2020 Census blocks.<br>Route and arrival data provided by permission of Valley Metro</div>'
        )
    )
    m.fit_bounds([[33.31, -111.995], [33.47, -111.862]])
    m.save(str(OUT / "map.html"))
    ax.set(
        xlim=(-111.995, -111.86),
        ylim=(33.307, 33.47),
        aspect=1.195,
        title="Where residents could benefit",
    )
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(loc="lower left", fontsize=8, framealpha=0.95)
    table = results["portfolios"].set_index("plan")
    totals = results["models"]
    budget = totals[totals.cap == 480].set_index("model")
    values = [
        484,
        budget.loc["M1 additions", "potential_reach"],
        budget.loc["M4 frequency", "potential_reach"],
        table.loc["with reserve", "potential_reach"],
        table.loc["full allowance", "potential_reach"],
    ]
    labels = [
        "Six-stop reference",
        "Stops only",
        "Frequency only",
        "Combined with reserve",
        "Combined without reserve",
    ]
    bx.axis("off")
    bx.set(xlim=(0, 1.12), ylim=(0, 1))
    bx.text(0, 0.94, "Potential reach by scenario", weight="bold", size=15)
    for i, (label, num) in enumerate(zip(labels, values)):
        y = 0.86 - i * 0.112
        bx.text(0, y, label, fontsize=11)
        bx.barh(
            y - 0.047,
            num / 19000,
            height=0.045,
            color=colors[0] if i == 3 else "#8296a9",
        )
        bx.text(
            num / 19000 + 0.02, y - 0.047, f"{num:,.0f}", va="center", weight="bold"
        )
    bx.text(
        0,
        0.166,
        "Qualifying residents are counted once.\nA scheduled improvement does not establish ridership.\nThe six-stop reference uses 29 extra bus-minutes.\nAlternatives use up to 480 per weekday.",
        fontsize=10,
        linespacing=1.32,
    )
    bx.text(
        0,
        0.04,
        "2020 Census  •  MAG segments  •  © OpenStreetMap contributors\nRoute and arrival data provided by permission of Valley Metro",
        fontsize=8,
    )
    fig.suptitle(
        "Tempe   /   Broader access through stops and service", size=16, weight="bold"
    )
    fig.savefig(OUT / "reach.png", dpi=175)
    plt.close(fig)
