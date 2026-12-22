"""
Builds the one data file the dashboard ships.

Run from the project folder:    python make_dashboard_data.py
Reads : data/raw/*.csv, data/raw/*.geojson
Writes: data/processed/dashboard_data.json
        sales: town, flat type, period, exact price, area and lease in months. No block,
               street or month. Grouped by period, type and town, cheapest first.
        trend: typical price a year by town and flat type (medians of individual sales)
        map:   simplified planning-area outlines (approximate; see town_area_match.csv)
"""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
MIN_SALES = 20            # same assumption as analysis.py
TOLERANCE_KM = 0.12       # how far a simplified outline may stray from the original

# --- sales --------------------------------------------------------------------
df = pd.read_csv(next((ROOT / "data" / "raw").glob("*.csv")), dtype=str, keep_default_na=False)
df["period"] = np.select([df["month"].between("2025-12", "2026-11"), df["month"].str[:4] == "2017"], ["now", "2017"], "")
everything = df
df = df[df["period"] != ""].copy()
lease = df["remaining_lease"].str.extract(r"^(\d+) years?(?: (\d+) months?)?$")
assert lease[0].notna().all()
df["lease_m"] = lease[0].astype(int) * 12 + lease[1].fillna("0").astype(int)
df["price"] = df["resale_price"].astype(float)
df["area10"] = (df["floor_area_sqm"].astype(float) * 10).round().astype(int)     # tenths of a sqm
assert (df["price"].round(2) == df["price"]).all()       # a few prices include cents: kept exactly
short = lambda v: int(v) if v == int(v) else round(float(v), 2)
towns = sorted(df["town"].unique())
# "Enough data": at least one town reaches the minimum in BOTH periods.
sizes = df.groupby(["flat_type", "period", "town"]).size()
types = [t for t in ["1 ROOM", "2 ROOM", "3 ROOM", "4 ROOM", "5 ROOM", "EXECUTIVE", "MULTI-GENERATION"]
         if all(sizes.get((t, p), pd.Series([0])).max() >= MIN_SALES for p in ("now", "2017"))]
sales = {}
for (p, t, town), g in df[df["flat_type"].isin(types)].groupby(["period", "flat_type", "town"]):
    g = g.sort_values(["price", "area10", "lease_m"])
    step = np.diff(g["price"].to_numpy(), prepend=0)          # price as steps up from the last one
    sales.setdefault(p, {}).setdefault(t, {})[town] = [[short(round(v, 2)) for v in step], g["area10"].tolist(), g["lease_m"].tolist()]

# --- typical (median) price a year, for the small trend in the town panel ----------------
# Ten windows that never overlap, so no sale counts twice: calendar 2017 to 2024, then January
# to November 2025, then the past 12 months. Under 20 sales: left out ("too few sales").
m = everything["month"]
everything["window"] = np.select([m.between("2025-12", "2026-11"), m <= "2025-11"], ["now", m.str[:4]], "")
WINDOWS = [str(y) for y in range(2017, 2026)] + ["now"]
everything["price"] = everything["resale_price"].astype(float)
med = everything[everything["window"].ne("") & everything["flat_type"].isin(types)].groupby(["flat_type", "town", "window"])["price"].agg(["median", "size"])
trend = {t: {town: [round(float(med.loc[(t, town, w), "median"])) if (t, town, w) in med.index and med.loc[(t, town, w), "size"] >= MIN_SALES else None
                    for w in WINDOWS] for town in towns} for t in types}

# --- map: simplify shared borders ONCE so neighbours still touch --------------------
geo = json.loads(next((ROOT / "data" / "raw").glob("*.geojson")).read_text())["features"]
match = pd.read_csv(ROOT / "data" / "processed" / "town_area_match.csv")
owner = {a.upper(): r.hdb_town for r in match.itertuples() for a in r.ura_planning_areas.split(" + ")}
SKIP = {"WESTERN ISLANDS", "SOUTHERN ISLANDS", "NORTH-EASTERN ISLANDS"}     # offshore, no HDB towns
KM_LAT, KM_LON = 110.574, 111.320 * np.cos(np.radians(1.35))
rings = []
for f in geo:
    a = f["properties"]["PLN_AREA_N"]
    if a in SKIP:
        continue
    g = f["geometry"]
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        for r in poly:
            pts = [(round(x, 6), round(y, 6)) for x, y, *_ in r]
            pts = [q for i, q in enumerate(pts) if i == 0 or q != pts[i - 1]]
            rings.append((owner.get(a, ""), a, pts[:-1] if pts[0] == pts[-1] else pts))
near = defaultdict(set)                       # every point's neighbours, over all outlines
for _, _, r in rings:
    for i, q in enumerate(r):
        near[q] |= {r[i - 1], r[(i + 1) % len(r)]}
corner = {q for q, n in near.items() if len(n) > 2}       # where three or more borders meet


def simplify(line):
    """Douglas-Peucker: drop points that stray less than the tolerance from a straight line."""
    P = np.array(line) * [KM_LON, KM_LAT]
    keep, stack = {0, len(P) - 1}, [(0, len(P) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        d, v = P[j] - P[i], P[i + 1:j] - P[i]
        n = np.hypot(*d)
        dist = np.abs(d[0] * v[:, 1] - d[1] * v[:, 0]) / n if n else np.hypot(*v.T)
        k = int(dist.argmax())
        if dist[k] > TOLERANCE_KM:
            k += i + 1
            keep.add(k)
            stack += [(i, k), (k, j)]
    return [line[k] for k in sorted(keep)]


x0, y1 = min(q[0] for *_, r in rings for q in r), max(q[1] for *_, r in rings for q in r)
xy = lambda q: (round((q[0] - x0) * KM_LON * 20), round((y1 - q[1]) * KM_LAT * 20))      # 1 unit = 50 m
shapes, border_use = defaultdict(list), defaultdict(int)
lines = defaultdict(list)
for town, area, r in rings:
    cuts = [i for i, q in enumerate(r) if q in corner] or [0]
    out = []
    for a, b in zip(cuts, cuts[1:] + [cuts[0] + len(r)]):
        arc = [r[i % len(r)] for i in range(a, b + 1)]
        flip = arc[0] > arc[-1] or (arc[0] == arc[-1] and arc[1] > arc[-2])     # one fixed direction
        s = simplify(arc[::-1] if flip else arc)
        lines[town or area].append(tuple(xy(q) for q in s))
        out += (s[::-1] if flip else s)[:-1]
    pts = [xy(q) for q in out]
    if len(set(pts)) > 2:
        shapes[town or area].append(pts)
path = lambda pts: "M" + "L".join(f"{x},{y}" for x, y in pts) + "Z"
# outline of a town = its border lines used once (a line used twice is inside the town)
outline = {t: "".join("M" + "L".join(f"{x},{y}" for x, y in l) for l in set(ls) if ls.count(l) == 1) for t, ls in lines.items()}
W = max(x for s in shapes.values() for r in s for x, _ in r)
H = max(y for s in shapes.values() for r in s for _, y in r)
centre = {r.hdb_town: xy((r.centre_lon, r.centre_lat)) for r in match.itertuples()}
data = {
    "towns": towns, "types": types, "min_sales": MIN_SALES, "sales": sales,
    "trend": {"windows": WINDOWS, "typical": trend},
    "map": {"width": W, "height": H, "centre": centre,
            "towns": {t: {"fill": "".join(path(r) for r in shapes[t]), "line": outline[t]} for t in towns},
            "other": "".join(path(r) for t, rs in shapes.items() if t not in towns for r in rs)},
}
out = ROOT / "data" / "processed" / "dashboard_data.json"
out.write_text(json.dumps(data, separators=(",", ":")))
n = sum(len(v[0]) for p in sales.values() for t in p.values() for v in t.values())
print(f"{n:,} sales, types {types}, map {W}x{H}, {sum(map(len, [m['fill'] for m in data['map']['towns'].values()])) / 1024:.0f} KB of outlines")
print(f"{out.relative_to(ROOT)}: {out.stat().st_size / 1024:.0f} KB")
