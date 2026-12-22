"""Make decision layers from the reviewed 50-site shortlist."""

import json
from html import escape
import folium as fl
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import shapely as sh
from expanded_equity import OUT, ROOT, MAP


def draw():
    s = pd.read_csv(
        OUT / "shortlist.csv", dtype={"shape_id": str, "route": str, "block_group": str}
    )
    geometries = json.loads((MAP / "map_geometry.json").read_text())
    routes = json.loads((OUT / "routes.json").read_text())
    b = pd.read_csv(MAP / "residential_blocks.csv", dtype={"id": str})
    a = pd.read_csv(OUT / "areas.csv", dtype={"block_group": str})
    a = a[(a.scenario == "all_50") & a.need_after.eq(0)]
    missed = b[b.id.str[:12].isin(a.block_group)]
    old = pd.read_csv(MAP / "existing_hotspots.csv")
    m = fl.Map(
        location=[33.39, -111.94],
        zoom_start=12,
        tiles="OpenStreetMap",
        control_scale=True,
        prefer_canvas=True,
    )
    fl.GeoJson(
        geometries["boundary"],
        name="Tempe",
        style_function=lambda _: dict(fillOpacity=0, weight=1, color="#243349"),
    ).add_to(m)
    lines = fl.FeatureGroup(name="Weekday route shapes").add_to(m)
    for route, paths in routes.items():
        for path in paths:
            fl.PolyLine(
                path,
                color="#26577c",
                opacity=0.46,
                weight=2.5,
                tooltip="Route " + route,
            ).add_to(lines)
    background = fl.FeatureGroup(name="Existing stops", show=False).add_to(m)
    for r in old.itertuples():
        fl.CircleMarker(
            [r.stop_lat, r.stop_lon],
            radius=4,
            weight=1,
            color="#546071",
            fill=True,
            fill_opacity=0.7,
            tooltip=f"{r.stop_id} · {escape(r.stop_name)}",
        ).add_to(background)
    gap = fl.FeatureGroup(name="Zero-coverage group demand").add_to(m)
    for r in missed.itertuples():
        fl.CircleMarker(
            [r.lat, r.lon],
            radius=4,
            color="#af4220",
            weight=1,
            fill=True,
            fill_opacity=0.75,
            tooltip=f"{r.pop20} residents in a zero-coverage group",
        ).add_to(gap)
    labels = ["30-minute plan", "Extra access sites", "Other walk or route benefits"]
    colors = ["#006c60", "#3859c1", "#805087"]
    layers = [fl.FeatureGroup(name=l).add_to(m) for l in labels]
    features = []
    for r in s.to_dict("records"):
        k = 0 if r["30_min"] == "add" else 1 if r["access_only"] == "add" else 2
        label = escape(r["nearby_streets"])
        info = f"""<b>{r['site']} · Route {r['route']} · direction {r['direction_id']}</b><br>{label}<br>{r['lat']:.6f}, {r['lon']:.6f}<br>{labels[k]}<br>Opposite stop {r['return_stop']} · {r['between_sides_m']:.0f} m walk<br>Route spacing {r['spacing_m']:.0f} m<br>Newly covered in group {r['group']}: {r['new_residents_group']} residents<br>Group counts repeat across directions.<br>Field clearance pending."""
        icon = fl.DivIcon(
            icon_anchor=(13, 13),
            icon_size=(26, 26),
            html=f'<div style="font:bold 13px/23px Arial;text-align:center;background:{colors[k]};color:white;border:2px solid white;border-radius:50%;box-shadow:0 1px 4px #333">{r["group"]}</div>',
        )
        fl.Marker(
            [r["lat"], r["lon"]],
            icon=icon,
            tooltip=f"{r['site']} · {label}",
            popup=fl.Popup(info, max_width=300),
        ).add_to(layers[k])
        features.append(
            dict(
                type="Feature",
                geometry=dict(type="Point", coordinates=[r["lon"], r["lat"]]),
                properties=r,
            )
        )
    (OUT / "sites.geojson").write_text(
        json.dumps(dict(type="FeatureCollection", features=features), allow_nan=False)
    )
    fl.LayerControl().add_to(m)
    legend = "".join(
        f'<div style="color:{c}">● {l}</div>' for c, l in zip(colors, labels)
    )
    m.get_root().html.add_child(
        fl.Element(
            f'<div style="position:fixed;bottom:26px;left:12px;background:white;padding:12px;z-index:999;font:13px/1.5 Arial;max-width:290px"><b>Tempe • 50 directional candidates</b>{legend}Red dots: groups still without coverage<br>Zoom in for both directions. Click a pin for coordinates.<br>Route and arrival data provided by permission of Valley Metro</div>'
        )
    )
    m.fit_bounds([[33.311, -111.99], [33.466, -111.871]])
    m.save(str(OUT / "map.html"))
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 7), layout="constrained")
    roads = sh.from_wkt(
        pd.read_csv(ROOT / "segment_master.csv").geometry_wkt.dropna().to_numpy()
    )
    ax.add_collection(
        LineCollection(
            [
                list(l.coords)
                for l in sh.get_parts(roads)
                if l.geom_type == "LineString"
            ],
            colors="#d1dae0",
            lw=0.65,
        )
    )
    for poly in sh.get_parts(sh.geometry.shape(geometries["boundary"])):
        ax.plot(*poly.exterior.xy, color="#92a5af", lw=0.75)
    ax.scatter(
        missed.lon, missed.lat, s=12, color="#af4220", label="Zero-coverage groups"
    )
    for group, frame in s.groupby("group"):
        x, y = frame.lon.mean(), frame.lat.mean()
        k = 0 if group <= 3 else 1 if group <= 6 else 2
        ax.text(
            x,
            y,
            str(group),
            ha="center",
            va="center",
            fontsize=8,
            weight="bold",
            color="white",
            bbox=dict(boxstyle="circle,pad=.24", fc=colors[k], ec="white"),
        )
    ax.set(
        xlim=(-111.99, -111.868),
        ylim=(33.31, 33.47),
        aspect=1.195,
        title="40 locations • 50 directional stops",
    )
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(loc="lower left", fontsize=8)
    v = (
        pd.read_csv(OUT / "scenarios.csv")
        .set_index("scenario")
        .loc[["30_min", "access_only", "all_50"]]
    )
    bx.axis("off")
    for i, (name, row) in enumerate(v.iterrows()):
        y = 0.89 - i * 0.245
        bx.text(
            0.04,
            y,
            f"{int(row.added)} stops   /   {labels[i] if i<2 else 'All candidates'}",
            color=colors[i],
            weight="bold",
            size=14,
        )
        bx.barh(y - 0.063, row.gain / 650, left=0.04, height=0.052, color=colors[i])
        bx.text(
            0.04,
            y - 0.14,
            f"{int(row.gain)} more residents   ·   {row.minutes:.1f} extra bus-min/day",
            fontsize=12,
        )
    bx.text(
        0.04,
        0.135,
        "Twelve stops capture the full 400 m coverage gain.\nThe other 38 can improve access to specific routes.\nRed dots represent Census block points.",
        size=11,
        linespacing=1.45,
    )
    bx.text(
        0.04,
        0.038,
        "Screening only  •  2020 Census  •  © OpenStreetMap contributors\nRoute and arrival data provided by permission of Valley Metro",
        fontsize=8,
    )
    bx.set(xlim=(0, 1.05), ylim=(0, 1))
    fig.suptitle(
        "Tempe   /   How much does expanding the network change access?",
        weight="bold",
        size=16,
    )
    fig.savefig(OUT / "comparison.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    draw()
