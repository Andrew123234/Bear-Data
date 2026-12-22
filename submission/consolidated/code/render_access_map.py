"""Render a static map and interactive route and pedestrian layers."""

from pathlib import Path
import json
import folium as fl
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import shapely as sh
from html import escape

root = Path(__file__).resolve().parents[1]
out = root / "optimization" / "access_map"
geom = json.loads((out / "map_geometry.json").read_text())
sites = pd.read_csv(out / "proposed_pairs.csv", dtype={"route": str, "shape_id": str})
blocks = pd.read_csv(out / "newly_reached_blocks.csv", dtype={"id": str})
f = pd.read_csv(out / "existing_hotspots.csv", dtype={"stop_id": str})
b = pd.read_csv(out / "residential_blocks.csv")
names = [
    "Hardy & Riviera",
    "McClintock & Diamond",
    "McClintock & Citation",
    "McClintock & Julie",
    "Mill & Palmcroft",
]
review = [
    "Hold for US 60 structure and curb review",
    "First field visit",
    "Check 82 m block connector",
    "Check sensitivity to 400 m cutoff",
    "Check 199 m crossing path",
]
sites["intersection"] = [names[i - 1] for i in sites.pair]
sites["review"] = [review[i - 1] for i in sites.pair]
sites.to_csv(out / "proposed_pairs.csv", index=False)
ink = "#152c43"
teal = "#007872"
orange = "#cc5217"
purple = "#713c9f"
blue = "#1264c4"
gold = "#a36604"
both = f.high_access & f.high_congestion
f["category"] = np.select(
    [both, f.high_access, f.high_congestion],
    ["Both", "High access", "High congestion"],
    default="Other",
)
palette = {
    "Other": "#93a2ab",
    "High access": teal,
    "High congestion": orange,
    "Both": purple,
}
f[both].sort_values("walk_pop", ascending=False).to_csv(
    out / "joint_hotspots.csv", index=False
)
center = sites.groupby("pair")[["lat", "lon"]].mean()


def details(r):
    return (
        f"<b>{r.pair} · {r.intersection}</b><br>Route {r.route} · direction {r.direction_id} · {r.shape_trips} trips on shape {r.shape_id}<br>"
        f"{r.lat:.6f}, {r.lon:.6f}<br>{r.spacing_m} m along route to nearest same-direction stop<br>"
        f"{r.route_offset_m} m to route line · {r.between_sides_m} m between sides<br>"
        f"{r.incremental_pair_population} residents for the pair (count once)<br>{r.review}<br>Field verification required"
    )


m = fl.Map(
    location=[33.388, -111.934],
    zoom_start=12,
    tiles="OpenStreetMap",
    control_scale=True,
    prefer_canvas=True,
)
fl.GeoJson(
    geom["boundary"],
    name="Tempe boundary",
    style_function=lambda _: dict(color=ink, fillOpacity=0, weight=1.2),
).add_to(m)
routecolors = {"81": "#446cc2", "66": "#bb6d00", "62": "#177b71"}
for route, tracks in geom["routes"].items():
    layer = fl.FeatureGroup(name=f"Route {route} · primary shapes").add_to(m)
    for path in tracks:
        fl.PolyLine(
            path,
            color=routecolors[route],
            weight=3,
            opacity=0.55,
            tooltip=f"Route {route}",
        ).add_to(layer)
for category, color in palette.items():
    layer = fl.FeatureGroup(name=category + " stops", show=category != "Other").add_to(
        m
    )
    for r in f[f.category == category].itertuples():
        count = (
            "Unlinked"
            if pd.isna(r.walk_pop)
            else f"{int(r.walk_pop):,} residents within 400 m"
        )
        label = f"<b>{escape(r.stop_name)} · {r.stop_id}</b><br>{category} · {count}<br>Congestion {r.score_congestion_reliability:.3f}<br>Routes {r.routes}"
        fl.CircleMarker(
            [r.stop_lat, r.stop_lon],
            radius=6 if category == "Both" else 4,
            color="white",
            weight=1,
            fill=True,
            fill_color=color,
            fill_opacity=0.96,
            tooltip=label,
        ).add_to(layer)
layer = fl.FeatureGroup(name="Populated blocks · 2020", show=False).add_to(m)
for r in b.itertuples():
    fl.CircleMarker(
        [r.lat, r.lon],
        radius=2 + min(6, np.sqrt(r.pop20) / 5),
        weight=0,
        fill=True,
        fill_color=teal if r.served else "#b86c26" if r.linked else "#aaa",
        fill_opacity=0.55,
        tooltip=f"{r.pop20} residents · "
        + (
            "served"
            if r.served
            else "beyond 400 m or disconnected" if r.linked else "unlinked"
        ),
    ).add_to(layer)
walk = fl.FeatureGroup(name="Walk paths and new demand").add_to(m)
for w in geom["walks"]:
    r = blocks[blocks.id == w["block"]].iloc[0]
    path = w["path"]
    fl.PolyLine(
        path,
        color=ink,
        opacity=0.85,
        weight=3,
        tooltip=f"Pair {w['pair']} · {r['walk_'+str(w['direction'])+'_m']:.0f} m including connector",
    ).add_to(walk)
    fl.PolyLine(
        [path[-1], [r.lat, r.lon]], color=orange, dash_array="4 5", weight=3
    ).add_to(walk)
for r in blocks.itertuples():
    fl.CircleMarker(
        [r.lat, r.lon],
        radius=7,
        color=ink,
        weight=2,
        fill=True,
        fill_color="#f8c555",
        fill_opacity=1,
        tooltip=f"{r.pop20} residents · block {r.id}<br>Existing {r.baseline_m:.0f} m · proposed {r.walk_0_m:.0f} / {r.walk_1_m:.0f} m<br>Connector {r.snap_m:.0f} m",
    ).add_to(walk)
pins = fl.FeatureGroup(name="Candidate boarding points").add_to(m)
for r in sites.itertuples():
    color = gold if r.pair == 1 else blue
    icon = fl.DivIcon(
        icon_size=(26, 26),
        icon_anchor=(13, 13),
        html=f'<div style="font:bold 15px/24px Arial;color:white;text-align:center;background:{color};border-radius:50%;border:2px solid white;box-shadow:0 1px 5px #444">{r.pair}</div>',
    )
    fl.Marker(
        [r.lat, r.lon],
        icon=icon,
        popup=fl.Popup(details(r), max_width=330),
        tooltip=f"{r.intersection} · route {r.route}, direction {r.direction_id}",
    ).add_to(pins)
fl.LayerControl(collapsed=True).add_to(m)
legend = f"""<div style="position:fixed;bottom:28px;left:12px;z-index:1000;background:white;color:{ink};padding:14px;border-radius:9px;box-shadow:0 2px 8px #0003;font:13px/1.55 Arial;max-width:305px"><b style="font-size:17px">Tempe · bus access</b><br>Top 10% of existing stops by measure<br><b style="color:{teal}">● Access</b>　<b style="color:{orange}">● Congestion</b>　<b style="color:{purple}">● Both</b><br><b style="color:{blue}">② Screening pair</b>　<b style="color:{gold}">① Hold</b><br>Zoom in to inspect both sides and walks.<br>Gold dots show newly reached blocks.<br>Dashed links are estimated connectors.<hr style="margin:6px 0">2020 Census · © OpenStreetMap contributors<br>Route and arrival data provided by permission of Valley Metro</div>"""
m.get_root().html.add_child(fl.Element(legend))
m.fit_bounds([[33.309, -111.986], [33.466, -111.875]])
m.save(str(out / "tempe_access.html"))
# Offline overview with local segment geometry.
fig = plt.figure(figsize=(12, 9), facecolor="#f7f7f3")
ax = fig.add_axes([0.025, 0.084, 0.53, 0.825])
ax.set_facecolor("#edf0ed")
boundary = sh.geometry.shape(geom["boundary"])
for poly in sh.get_parts(boundary):
    ax.fill(*poly.exterior.xy, color="white", ec="#a5b5b7", lw=0.9)
roads = sh.from_wkt(
    pd.read_csv(root / "segment_master.csv").geometry_wkt.dropna().to_numpy()
)
ax.add_collection(
    LineCollection(
        [
            np.array(line.coords)
            for line in sh.get_parts(roads)
            if line.geom_type == "LineString"
        ],
        colors="#d4dadd",
        lw=0.65,
    )
)
for route, tracks in geom["routes"].items():
    for path in tracks:
        ax.plot(*np.array(path).T[::-1], color="#8aa7c6", lw=1.2)
for cat, color in palette.items():
    sub = f[f.category == cat]
    ax.scatter(
        sub.stop_lon,
        sub.stop_lat,
        s={"Other": 4, "Both": 42}.get(cat, 21),
        color=color,
        edgecolors="white",
        linewidths=0.4,
        zorder=4,
    )
for i, r in center.iterrows():
    ax.text(
        r.lon,
        r.lat,
        str(i),
        ha="center",
        va="center",
        color="white",
        weight="bold",
        fontsize=11,
        zorder=9,
        bbox=dict(
            boxstyle="circle,pad=.35", fc=gold if i == 1 else blue, ec="white", lw=1.5
        ),
    )
for name, x, y in [
    ("University Dr", -111.984, 33.423),
    ("Apache Blvd", -111.913, 33.416),
    ("US 60", -111.983, 33.388),
    ("Baseline Rd", -111.982, 33.379),
    ("Elliot Rd", -111.982, 33.350),
    ("Warner Rd", -111.982, 33.335),
]:
    ax.text(
        x,
        y,
        name,
        color="#526579",
        fontsize=8,
        bbox=dict(fc="white", ec="none", alpha=0.85, pad=1),
        zorder=6,
    )
ax.set(xlim=(-111.99, -111.869), ylim=(33.31, 33.465), aspect=1.195)
ax.axis("off")
ax.plot([-111.984, -111.9625], [33.316] * 2, color=ink, lw=2)
ax.text(-111.984, 33.318, "2 km", fontsize=8, color=ink)
ax.text(-111.88, 33.456, "N ↑", fontsize=10, color=ink)


def txt(x, y, t, size=11, c=ink, bold=False):
    fig.text(
        x, y, t, fontsize=size, color=c, weight="bold" if bold else "normal", va="top"
    )


txt(0.075, 0.97, "Tempe  /  Bus access and congestion", 23, bold=True)
txt(0.56, 0.894, "Existing stops  •  top 10% by measure", 14, bold=True)
for i, (cat, col) in enumerate(list(palette.items())[1:]):
    txt(
        0.56,
        0.846 - 0.035 * i,
        "●  " + cat + (" only" if cat != "Both" else ""),
        11,
        col,
        True,
    )
    txt(0.765, 0.846 - 0.035 * i, str(sum(f.category == cat)) + " stops", 11)
txt(
    0.56,
    0.725,
    "Access counts residents within a 400 m walk.\nCongestion uses the project’s reliability score.",
    10,
)
txt(0.56, 0.645, "Five pairs for field review", 15, bold=True)
for i, r in enumerate(sites.iloc[::2].itertuples()):
    y = 0.59 - i * 0.079
    txt(0.56, y, f"{r.pair}   {r.intersection}", 12, gold if i == 0 else blue, True)
    txt(
        0.59,
        y - 0.031,
        f"Route {r.route}   /   {r.incremental_pair_population} residents   /   "
        + (
            "hold for bridge review"
            if i == 0
            else ("first visit" if i == 1 else "verify on site")
        ),
        10,
    )
txt(
    0.56,
    0.176,
    "Each number represents two directional stops.\nCounts use 2020 Census block points newly within\n400 m of both sides. No construction approval implied.",
    10,
)
txt(
    0.077,
    0.056,
    "2020 Census blocks  •  © OpenStreetMap contributors  •  MAG segments  •  Weekday service, 16 Dec 2026",
    8,
)
txt(0.077, 0.035, "Route and arrival data provided by permission of Valley Metro", 8)
fig.savefig(out / "tempe_access.png", dpi=180)

# Portable GIS points preserve direction and map identifiers.
features = [
    {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
        "properties": r,
    }
    for r in sites.to_dict("records")
]
(out / "boarding_points.geojson").write_text(
    json.dumps({"type": "FeatureCollection", "features": features}, indent=2)
)
