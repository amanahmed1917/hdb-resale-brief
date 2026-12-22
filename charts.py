"""
Static charts for the slides, report and landing page. Style comes only from design/tokens.json.

Run from the project folder:    python charts.py      (after analysis.py and build_design.py)
Reads : data/processed/*.csv and key_numbers.json, and the raw sales for the dots
Writes: figures/slides/*.svg   for the 1280 x 720 slides (text at 16pt)
        figures/report/*.svg   for the report and its PDF
        figures/phone/*.svg    the same charts redrawn for a narrow screen
        figures/wide/*.svg     the landing page's one bar
        figures/signature_chart.svg   the main chart with its title, to use on its own
Titles and source lines are real text on the page, except in signature_chart.svg.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import matplotlib.text as mtext
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.collections import LineCollection
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path as Shape

ROOT = Path(__file__).resolve().parent
GEN = ROOT / "design" / "generated"
FIG = ROOT / "figures"
for f in (GEN / "static").glob("*.ttf"):
    font_manager.fontManager.addfont(f)
plt.style.use(GEN / "chart.mplstyle")
T = json.loads((ROOT / "design" / "tokens.json").read_text())
C = json.loads((GEN / "colours.json").read_text())
V = {k: d["value"] for k, d in json.loads((ROOT / "data/processed/key_numbers.json").read_text()).items()}
SIZES = {"slides": (12.33, T["slide_pt"]["label"]), "report": (6.77, T["chart_pt"]["report"]), "phone": (3.73, T["chart_pt"]["label"]),
         "wide": (12.67, T["web_px"]["body"] * 0.75)}      # wide: the landing page only
# text sizes by kind: the one big figure, the middle size, a panel heading
WEB = lambda k: T["web_px"][k] * 0.75
BIG = {"slides": T["slide_pt"]["display"], "report": T["print_pt"]["display"], "phone": T["web_px_phone"]["display"] * 0.75, "wide": WEB("display")}
MID = {"slides": T["slide_pt"]["name"], "report": T["print_pt"]["heading"], "phone": T["web_px_phone"]["heading"] * 0.75, "wide": WEB("heading")}
SUBHEAD = {"slides": T["slide_pt"]["body"], "report": T["print_pt"]["body"], "phone": T["web_px_phone"]["body"] * 0.75, "wide": WEB("body")}
BUDGET, LEASE = V["example_budget"], V["example_lease_needed"]
STRONG = dict(fontweight="semibold")
HEAD = dict(family=T["font"]["headline"], fontweight="semibold")
num = lambda x: f"{int(np.floor(x + 0.5)):,}"          # halves round up, as on the dashboard
SOURCE = "Source: HDB resale flat prices, data.gov.sg, Dec 2025 to Nov 2026. Prices are not adjusted for inflation."


def name(town):
    return town.title()


def out(kind, file):
    (FIG / kind).mkdir(parents=True, exist_ok=True)
    return FIG / kind / file


def canvas(kind, height):
    """One plain drawing area over the whole chart, measured in ems (1 em = the label size)."""
    width, pt = SIZES[kind]
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes([0, 0, 1, 1])
    w, h = width * 72 / pt, height * 72 / pt
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.axis("off")
    return fig, ax, w, h, pt


def bar(ax, x0, x1, y, parts, height=1.15):
    group_bar(ax, y, parts, height, x0, x1)


def key_row(ax, x, y, pt, words=("Fits", "Short lease", "Over budget"), step=(4.6, 8.4, 0)):
    for i, text in enumerate(words):
        parts = [0, 0, 0]; parts[i] = 1
        bar(ax, x, x + 1.25, y, parts)
        ax.text(x + 1.8, y, text, va="center", fontsize=pt)
        x += step[i]


PROBLEMS = []


def check_labels(fig, path):
    """Two labels overlap, or one runs off the edge? Every problem is listed at the end and stops the build."""
    path = path.relative_to(FIG)
    r = fig.canvas.get_renderer(); fig.draw_without_rendering()
    texts = [t for t in fig.findobj(mtext.Text) if t.get_text().strip() and t.get_visible()]
    edge, boxes = fig.bbox, [(t.get_text(), t.get_window_extent(r)) for t in texts]
    for i, (a, x) in enumerate(boxes):
        if min(x.x0 - edge.x0, edge.x1 - x.x1, x.y0 - edge.y0, edge.y1 - x.y1) < -2:
            PROBLEMS.append(f"{path}: '{a}' runs off the edge")
        for b, y in boxes[i + 1:]:
            over = min(x.x1, y.x1) - max(x.x0, y.x0), min(x.y1, y.y1) - max(x.y0, y.y0)
            if over[0] > 1 and over[1] > 0.25 * min(x.height, y.height):
                PROBLEMS.append(f"{path}: '{a}' overlaps '{b}'")


def save(fig, path):
    check_labels(fig, path)
    fig.savefig(path, metadata={"Date": None})
    plt.close(fig)
    print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB")


def stripes(ax, patch, period, line, colour, z=None):
    """Diagonal stripes clipped to a shape. Sizes in CSS pixels, so charts and web pages match."""
    inch = ax.figure.dpi_scale_trans
    box = patch.get_path().get_extents(patch.get_patch_transform() + ax.transData + inch.inverted())
    step, tall = period / 96 * 2 ** 0.5, box.height
    x = np.arange(np.floor((box.x0 - tall) / step) * step, box.x1 + step, step)
    lines = LineCollection([[(a, box.y0), (a + tall, box.y1)] for a in x], colors=colour, linewidths=line * 0.75, transform=inch, zorder=z or patch.get_zorder())
    ax.add_collection(lines, autolim=False)
    lines.set_clip_path(patch)


def group_bar(ax, y, parts, height, x0=0.0, x1=1.0):
    """One bar: FITS (teal), SHORT LEASE (amber, striped), OVER BUDGET (grey, outlined)."""
    total, at = sum(parts), 0.0
    lo, hi = ax.get_xlim()                                          # the white gap, in the chart's own units
    gap = T["layout"]["gap_px"] * 0.75 * (hi - lo) / (ax.get_position().width * ax.figure.get_figwidth() * 72)
    styles = (dict(fc=C["fits"], ec="none", lw=0), dict(fc=C["short"], ec="none", lw=0),
              dict(fc=C["over"], ec=C["over_line"], lw=0.6))
    for i, (n, style) in enumerate(zip(parts, styles)):
        w = n / total * (x1 - x0)
        if w > 0:
            left = x0 + at + (gap / 2 if at > 0 else 0)
            shape = ax.add_patch(Rectangle((left, y - height / 2), max(w - (gap / 2 if at > 0 else 0) - (gap / 2 if at + w < x1 - x0 - 1e-9 else 0), w * 0.2),
                                           height, **style))
            if i == 1:
                stripes(ax, shape, T["layout"]["stripe_px"], T["layout"]["stripe_line_px"], C["short_line"])
        at += w


# ---- slide 1: what the lease has to cover ------------------------------------------------
def lease_clock(kind):
    fig, ax, w, h, pt = canvas(kind, 3.45)
    ends, left = V["bedok_in_budget_lease_ends_age"], V["bedok_in_budget_typical_lease"]
    age, x1 = V["example_age"], w * 0.83
    X = lambda a: (a - age) / LEASE * x1
    ys = (2.9, 9.0)
    for y, parts, stop, text in ((ys[0], (1, 0, 0), 95, f"{LEASE} years left: lasts to age 95"), (ys[1], (0, 1, 0), ends, f"{num(left)} years left: runs out at {num(ends)}")):
        ax.text(0, y - 2.2, text, va="center", fontsize=T["slide_pt"]["body"], **STRONG)
        bar(ax, 0, X(stop), y, parts, 2.4)
    ax.plot([X(ends) + 0.2, X(95)], [ys[1]] * 2, color=C["text_2"], lw=1.2, ls=(0, (4, 3)))
    ax.text(X(95) + 0.8, ys[1], f"{num(V['bedok_in_budget_lease_gap'])} years short", va="center", fontsize=pt)
    ax.text(X(95) + 0.8, ys[0], "Enough", va="center", fontsize=pt)
    ax.plot([X(95)] * 2, [1.4, 11.9], color=C["text"], lw=1.2)
    ax.plot([0, X(95)], [11.9] * 2, color=C["over_line"], lw=1)
    for a_, text, ha in ((age, f"Age {age} now", "left"), (95, "Age 95", "center")):
        ax.text(X(a_), 13.0, text, ha=ha, va="center", fontsize=pt, color=C["text_2"])
    save(fig, out(kind, "01_lease_clock.svg"))


# ---- slide 2: one bar for every sale ---------------------------------------------------------
def split(kind):
    """41% above the bar, 20% below it. Nothing else is large."""
    phone = kind == "phone"
    fig, ax, w, h, pt = canvas(kind, {"slides": 4.5, "report": 1.74, "phone": 2.1, "wide": 2.5}[kind])
    n = [V["fits_n_now"], V["short_n_now"], V["sales_now"] - V["within_n_now"]]
    e, thick = BIG[kind] / pt, {"slides": 4.4, "report": 2.6, "phone": 2.4, "wide": 2.6}[kind]     # e: the big figure, in ems
    share = lambda k: f"{num(V[k])}%"
    x_fit, x_in = w * n[0] / sum(n), w * V["within_pct_now"] / 100
    ax.text(0, e * 0.72, share("within_pct_now"), va="center", fontsize=BIG[kind], **HEAD)
    ax.text(e * 2.05, e * 0.8, f"within S${BUDGET:,}", va="center", fontsize=SUBHEAD[kind])
    y = e * 1.35 + 0.35
    ax.plot([0.05, 0.05, x_in - 0.1, x_in - 0.1], [y + 0.5, y, y, y + 0.5], color=C["text"], lw=1)
    y += 1.0 + thick / 2
    bar(ax, 0, w, y, n, thick)
    y += thick / 2 + 0.25
    ax.text(0, y + e * 0.55, share("fits_pct_now"), va="center", fontsize=BIG[kind], color=C["fits"], **HEAD)
    if phone:
        ax.text(e * 2.05, y + e * 0.62, f"also had {LEASE}+ years left", va="center", fontsize=SUBHEAD[kind])
        for i, (word, parts) in enumerate((("Lease too short", (0, 1, 0)), ("Over budget", (0, 0, 1)))):
            x = i * 11.5
            bar(ax, x, x + 1.25, y + e * 1.2 + 0.9, parts)
            ax.text(x + 1.8, y + e * 1.2 + 0.9, word, va="center", fontsize=pt)
    else:
        ax.text(0, y + e * 1.15, f"also had {LEASE}+\nyears left", va="top", fontsize=SUBHEAD[kind], linespacing=1.2)
        for x, text in ((x_fit, "Lease too short"), (x_in, "Over budget")):
            ax.text(x + 0.2, y + 0.95, text, va="center", fontsize=pt, color=C["text_2"])
    save(fig, out(kind, "02_split.svg"))


# ---- slide 4: every sale as a dot --------------------------------------------------------
def empty_corner(kind):
    """Every sale as a dot. The corner where budget AND lease both work is empty."""
    raw = pd.read_csv(next((ROOT / "data/raw").glob("*.csv")), dtype=str)
    raw = raw[(raw["flat_type"] == "4 ROOM") & raw["month"].between("2025-12", "2026-11")]
    part = raw["remaining_lease"].str.extract(r"^(\d+) years?(?: (\d+) months?)?$").fillna("0").astype(int)
    raw = raw.assign(lease=part[0] + part[1] / 12, price=raw["resale_price"].astype(float))
    (width, pt), phone = SIZES[kind], kind == "phone"
    big, head_pt, dot = (T["slide_pt"]["title"], T["slide_pt"]["body"], 34) if kind == "slides" else (T["chart_pt"]["title"] * 1.35, T["chart_pt"]["label"] * 1.15, 13)
    fig = plt.figure(figsize=(width, {"slides": 4.72, "report": 2.2, "phone": 5.6}[kind]))
    top = max(raw.loc[raw["town"].isin(["BEDOK", "ANG MO KIO"]), "price"]) / 1000
    for i, town in enumerate(("BEDOK", "ANG MO KIO")):
        k = town.lower().replace(" ", "_")
        d = raw[raw["town"] == town]
        fits = (d["price"] <= BUDGET) & (d["lease"] >= LEASE)
        short = (d["price"] <= BUDGET) & ~fits
        over = d["price"] > BUDGET
        assert (len(d), short.sum(), fits.sum()) == (V[f"{k}_sales_now"], V[f"{k}_short_lease_now"], 0)
        ax = fig.add_axes([0.17, 0.585 - i * 0.505, 0.83, 0.365] if phone else [0.082 + i * 0.476, 0.175, 0.442, 0.71])
        up = 0 if kind == "slides" else 45                          # shorter charts: the words need more room
        ax.set_xlim(38, 98); ax.set_ylim(120 - 1.6 * up, top + 70)
        lo = ax.get_ylim()[0]
        ax.add_patch(Rectangle((LEASE, lo), 98 - LEASE, BUDGET / 1000 - lo, fc=C["fits_wash"], ec="none", zorder=0))
        ax.plot([LEASE, LEASE], [lo, ax.get_ylim()[1]], color=C["text_2"], lw=1, zorder=1)
        ax.plot([38, 98], [BUDGET / 1000] * 2, color=C["text_2"], lw=1, zorder=1)
        ax.scatter(d.loc[over, "lease"], d.loc[over, "price"] / 1000, s=dot, fc=C["over_dot"], ec=C["over_line"], lw=0.6, zorder=2)
        ax.scatter(d.loc[short, "lease"], d.loc[short, "price"] / 1000, s=dot, fc=C["short"], ec=C["background"], lw=0.5, zorder=3)
        ax.text(0, 1.045, f"{name(town)}", transform=ax.transAxes, fontsize=head_pt, **STRONG)
        ax.text(1, 1.045, f"{len(d)} sales", transform=ax.transAxes, fontsize=pt, ha="right", color=C["text_2"])
        mid = (LEASE + 98) / 2
        ax.text(mid, 455 + up * 0.4, "None", ha="center", va="center", fontsize=big, color=C["fits"], **HEAD)
        ax.text(mid, 345 + up * 0.4, "in budget with\nenough lease", ha="center", va="top", fontsize=pt, color=C["text"], linespacing=1.1)
        ax.text(39, top + 50, f"{over.sum()} over budget", va="top", fontsize=pt, color=C["text"])
        ax.text(39, 345 + up * 0.4, f"{short.sum()} in budget,\nlease too short", va="top", fontsize=pt, color=C["text"], linespacing=1.1)
        ax.set_xticks([40, 50, 65, 80, 95])
        ax.set_yticks([200, 600, 1000])
        ax.set_yticklabels([] if i and not phone else [f"S${v}k" if v < 1000 else "S$1m" for v in ax.get_yticks()])     # the price axis is labelled once
        if not i and not phone:
            fig.text(0, ax.get_position().y1 + 0.045 * ax.get_position().height, "Price", fontsize=pt, color=C["text_2"])
        ax.tick_params(labelsize=pt, pad=pt * 0.375)
        for lab, v in zip(ax.get_yticklabels(), ax.get_yticks()):
            if v == BUDGET / 1000:
                lab.set(color=C["text"], fontweight="semibold")
        for lab, v in zip(ax.get_xticklabels(), ax.get_xticks()):
            if v == LEASE:
                lab.set(color=C["text"], fontweight="semibold")
        ax.set_xlabel("Years of lease left", fontsize=pt, labelpad=pt * 0.25)
    save(fig, out(kind, "04_empty_corner.svg"))


# ---- slide 9, the report and the dashboard: the signature chart ------------------------------------------------------------
def town_rows(ax, d, x, w, y0, step, pt, name_w=9.6, height=1.05):
    """Name, share that fits, three-group bar, number of sales. The same design everywhere."""
    x0, x1 = x + name_w + 3.8, x + w - 4.0
    for i, r in enumerate(d.itertuples()):
        y = y0 + i * step
        strong = STRONG if r.town in V["buyer_A"]["shortlist"] else {}
        ax.text(x, y, name(r.town), va="center", fontsize=pt, **strong)
        ax.text(x0 - 0.7, y, f"{r.fits_pct:.0f}%" if r.fits else "None", ha="right", va="center", fontsize=pt,
                color=C["text"] if r.fits else C["text_2"], **strong)
        bar(ax, x0, x1, y, [r.fits, r.short_lease, r.over_budget], height)
        ax.text(x + w, y, f"{r.sales:,}", ha="right", va="center", fontsize=pt, color=C["text_2"])
    return x0


def signature(kind):
    d = pd.read_csv(ROOT / "data/processed/town_groups_4room.csv", dtype={"period": str}).query("period == 'now'")
    if kind == "slides":                                           # two columns: some fit | none fit
        fig, ax, w, h, pt = canvas(kind, 4.85)
        some, none, half = d[d["fits"] > 0], d[d["fits"] == 0], w / 2 - 1.2
        key_row(ax, 0, 0.8, pt)
        for x, part, text in ((0, some, "Some sales fit"), (w / 2 + 1.2, none, "None sold that fits")):
            ax.text(x, 2.65, text, va="center", fontsize=pt, **STRONG)
            ax.text(x + half, 2.65, "Sales", va="center", ha="right", fontsize=pt, color=C["text_2"])
            town_rows(ax, part, x, half, 4.1, 1.265, pt, 9.4, 0.92)
    else:
        report = kind == "report"
        step, name_w, top = (1.3, 9.4, 2.2) if report else (1.75, 8.9, 4.0)
        fig, ax, w, h, pt = canvas(kind, (top - 0.6 + 26 * step) * SIZES[kind][1] / 72)
        x0 = name_w + 3.8
        if report:                                                 # label the first bar itself, no key
            r, x1 = d.iloc[0], w - 4.0
            for at, text, ha in ((0, "Fits", "left"), (r["fits"] / r["sales"], "Short lease", "left"), (1, "Over budget", "right")):
                ax.text(x0 + at * (x1 - x0), 0.75, text, ha=ha, va="center", fontsize=pt)
        else:
            key_row(ax, 0, 0.8, pt)
            ax.text(x0 - 0.7, 2.55, "Fits", ha="right", va="center", fontsize=pt)
        ax.text(w, 0.75 if report else 2.55, "Sales", ha="right", va="center", fontsize=pt, color=C["text_2"])
        town_rows(ax, d, 0, w, top, step, pt, name_w)
    save(fig, out(kind, "09_signature.svg"))


def signature_alone():
    """The main chart with its own title and source, for the README."""
    d = pd.read_csv(ROOT / "data/processed/town_groups_4room.csv", dtype={"period": str}).query("period == 'now'")
    pt = T["chart_pt"]["label"]
    fig = plt.figure(figsize=(7.7, 7.9))
    ax = fig.add_axes([0.03, 0.03, 0.94, 0.94])
    w, h = 7.7 * 0.94 * 72 / pt, 7.9 * 0.94 * 72 / pt
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.axis("off")
    a, b = (name(t) for t in V["buyer_A"]["shortlist"])
    ax.text(0, 0, f"At S${BUDGET:,}, {a} and {b}\nare where budget and lease most often meet", va="top", fontsize=T["chart_pt"]["title"], linespacing=0.98, **HEAD)
    ax.text(0, 5.2, f"Share of 4-room sales by town, past 12 months. Budget S${BUDGET:,}, {LEASE} years of lease needed.", va="center", fontsize=pt, color=C["text_2"])
    key_row(ax, 13.2, 7.4, pt)
    ax.text(12.5, 8.8, "Fits", ha="right", va="center", fontsize=pt)
    ax.text(w, 8.8, "Sales", ha="right", va="center", fontsize=pt, color=C["text_2"])
    town_rows(ax, d, 0, w, 10.2, 1.42, pt, 9.4)
    ax.text(0, h, SOURCE, va="bottom", fontsize=pt, color=C["text_2"])
    save(fig, FIG / "signature_chart.svg")


# ---- slide 5 and the report: the map ------------------------------------------------------------
MAP = json.loads((ROOT / "data/processed/dashboard_data.json").read_text())["map"]
GROUPS = pd.read_csv(ROOT / "data/processed/town_groups_4room.csv", dtype={"period": str}).query("period == 'now'").set_index("town")


def shape(d, x, y, k):
    """An SVG outline from the dashboard's own map file, scaled by k and moved to x, y."""
    points, codes = [], []
    for ring in d.split("M")[1:]:
        ring = [tuple(map(float, p.split(","))) for p in ring.rstrip("Z ").split("L")]
        points += [(x + a * k, y + b * k) for a, b in ring + ring[:1]]
        codes += [Shape.MOVETO] + [Shape.LINETO] * (len(ring) - 1) + [Shape.CLOSEPOLY]
    return Shape(points, codes)


def tier(r):
    """Which of the four teal steps a town gets: steps at 20%, 40% and 60%, as on the dashboard."""
    return min(4, 1 + int(5 * r["fits"] / r["sales"]))


def draw_map(ax, x, y, width, pt, named, halo=False):
    """Teal: the more sales fit, the darker. None fit: grey, striped amber by the share that was in budget but short on lease."""
    k = width / MAP["width"]
    ax.add_patch(PathPatch(shape(MAP["other"], x, y, k), fc=C["panel"], ec=C["rule"], lw=0.8, zorder=1))
    for t, r in GROUPS.iterrows():
        p = ax.add_patch(PathPatch(shape(MAP["towns"][t]["fill"], x, y, k), fc=C[f"fits_{tier(r)}"] if r["fits"] else C["over"], ec="none", zorder=2))
        if not r["fits"]:
            period = T["layout"]["map_stripe_px"]
            stripes(ax, p, period, period * r["short_lease"] / r["sales"], C["short_line"])
        ax.add_patch(PathPatch(p.get_path(), fc="none", ec=C["background"], lw=1.3, joinstyle="round", zorder=3))
    halo = [pe.withStroke(linewidth=pt * 0.28, foreground=C["background"])] if halo else []
    for t, (dx, dy, ha, text, strong) in named.items():
        cx, cy = MAP["centre"][t]
        ax.text(x + cx * k + dx, y + cy * k + dy, text, ha=ha, va="center", fontsize=pt, linespacing=1.1, zorder=5, path_effects=halo,
                color=C["text"] if strong else C["text_2"], **(STRONG if strong else {}))
    return width * MAP["height"] / MAP["width"]


def map_and_five():
    """Slide 5: the map, and beside it the five towns where most sales fit."""
    fig, ax, w, h, pt = canvas("slides", 4.75)
    draw_map(ax, 0, 1.1, w * 0.61, pt, {"WOODLANDS": (-2.0, -1.6, "right", "Woodlands", True), "CHOA CHU KANG": (-1.3, 0, "right", "Choa Chu Kang", True),
                                        "BEDOK": (0.9, 2.9, "left", "Bedok", False), "ANG MO KIO": (-2.1, -0.5, "right", "Ang Mo\nKio", False)}, halo=True)
    x0, y = w * 0.65, 1.0
    full = w - x0 - 3.2
    for t, r in GROUPS.sort_values("fits_pct", ascending=False).head(5).iterrows():
        lead = t in V["buyer_A"]["shortlist"]
        tone = dict(color=C["text"], **STRONG) if lead else dict(color=C["text_2"])
        ax.text(x0, y, name(t), va="center", fontsize=pt, **tone)
        ax.text(w, y, f"{r['fits']:,} of {r['sales']:,}", ha="right", va="center", fontsize=pt, color=C["text_2"])
        ax.add_patch(Rectangle((x0, y + 0.85), full * r["fits_pct"] / 100, 1.15, fc=C[f"fits_{tier(r)}"], ec="none"))
        ax.text(x0 + full * r["fits_pct"] / 100 + 0.5, y + 1.42, f"{num(r['fits_pct'])}%", va="center", fontsize=pt, **tone)
        y += 3.5
    ax.text(x0, y + 0.9, f"In {len(V['towns_none_fit_now'])} of {V['towns_shown_now']} towns, none sold that fits", va="center", fontsize=pt)
    ax.text(w * 0.19, h - 2.45, "White: no HDB town in this data, or too few sales", va="center", fontsize=pt, color=C["text_2"])
    save(fig, out("slides", "05_map.svg"))


def map_alone(kind):
    width, pt = {"report": (4.72, T["chart_pt"]["report"]), "phone": SIZES["phone"]}[kind]
    phone = kind == "phone"
    fig = plt.figure(figsize=(width, width * MAP["height"] / MAP["width"] + (0.2 if phone else 0.06)))
    ax = fig.add_axes([0, 0, 1, 1]); w, h = width * 72 / pt, fig.get_figheight() * 72 / pt
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.axis("off")
    draw_map(ax, 0, 1.2 if phone else 0.25, w, pt, {"WOODLANDS": (-1.6 if phone else -2.3, -1.5, "right", "Woodlands", True), "CHOA CHU KANG": (-0.9 if phone else -1.4, 0, "right", "Choa Chu\nKang" if phone else "Choa Chu Kang", True),
                                "BEDOK": (1.0, 2.6, "left", "Bedok", False), "ANG MO KIO": (-1.1 if phone else -2.2, -0.2, "right", "Ang Mo\nKio", False)})
    save(fig, out(kind, "05_map.svg"))


# ---- slide 3: two slopes. The fair one leads ------------------------------------------------------
def slopes(kind):
    phone = kind == "phone"
    fig, ax, w, h, pt = canvas(kind, {"slides": 3.7, "report": 1.95, "phone": 4.7}[kind])
    unit = {"slides": 0.115, "report": 0.115, "phone": 0.12}[kind]       # both slopes share one scale: ems per percentage point
    size, dots = {"slides": (7, 2.5), "report": (4.5, 1.6), "phone": (4.5, 1.6)}[kind], {"slides": (260, 60), "report": (90, 24), "phone": (90, 24)}[kind]

    def one(x0, x1, top, base, title, note, pre, prices, strong):
        a, b = V[f"{pre}fits_pct_2017"], V[f"{pre}fits_pct_now"]
        ya = top + ((3.4 + BIG[kind] / pt * 1.2) if strong else 5.0)
        yb, i, tone = ya + unit * (a - b), 0 if strong else 1, C["fits"] if strong else C["fits_2"]
        xa, xb = x0 + 0.7, x1 - (0.7 if strong else MID[kind] / pt * 1.95 + 1.1)
        ax.text(x0, top, title, va="center", fontsize=SUBHEAD[kind] if strong else pt, color=C["text"] if strong else C["text_2"], **(STRONG if strong else {}))
        if note:
            ax.text(x0, top + 1.3, note, va="center", fontsize=pt, color=C["text_2"])
        ax.plot([xa, xb], [ya, yb], color=tone, lw=size[i], solid_capstyle="round", zorder=2)
        ax.scatter([xa, xb], [ya, yb], s=dots[i], fc=tone, ec="none", zorder=3)
        big, up = (BIG if strong else MID)[kind], BIG[kind] / pt * 0.85 + 0.25
        figure = dict(va="center", fontsize=big, color=C["fits"] if strong else C["text_2"], **HEAD)
        ax.text(x0, ya - (up if strong else 1.6), f"{num(a)}%", ha="left", **figure)
        ax.text(x1, yb - up if strong else yb, f"{num(b)}%", ha="right", **figure)                 # the quiet 20% sits beyond the end of its line
        for x, label, price, ha in ((x0, "2017", prices[0], "left"), (x1, "Past 12 months", prices[1], "right")):
            ax.text(x, base, label, ha=ha, va="center", fontsize=pt, color=C["text"] if strong else C["text_2"])
            if price:
                ax.text(x, base + 1.35, f"S${price:,.0f}", ha=ha, va="center", fontsize=pt, color=C["text_2"])
    fair = ("Budget set at each period's typical price", "", "typical_budget_", (V["typical_price_2017"], V["typical_price_now"]), True)
    same = (f"Same S${BUDGET:,} budget:", "same dollar amount, while prices rose", "", ("", ""), False)
    if phone:
        one(0, w, 0.8, 11.0, *fair); one(0, w, 15.6, 30.6, *same)
    else:
        base = h - 2.1
        one(0, w * 0.56, 0.8, base, *fair); one(w * 0.655, w, 0.8, base, *same)
    save(fig, out(kind, "03_slopes.svg"))


# ---- slide 6: cheap town, or old flats? --------------------------------------------------------
SAME = pd.read_csv(ROOT / "data/processed/town_same_flat.csv", index_col=0)
NAMED = ["CHOA CHU KANG", "BEDOK", "ANG MO KIO"]
signed = lambda v: ("" if num(abs(v)) == "0" else "+" if v > 0 else chr(0x2212)) + f"{num(abs(v))}%"


def same_flat_three():
    """The slide: only the three towns in the title, large."""
    fig, ax, w, h, pt = canvas("slides", 4.6)
    left, right, name_pt, step, y0 = 17.5, w - 5.0, T["slide_pt"]["name"], 5.6, 5.0
    X = lambda v: left + (v + 31) / 41 * (right - left)
    ax.plot([X(0)] * 2, [2.0, y0 + 2 * step + 2.2], color=C["over_line"], lw=1.2)
    ax.text(X(0), 1.1, "Average town", ha="center", va="center", fontsize=pt, color=C["text_2"])
    for i, t in enumerate(NAMED):
        r, y = SAME.loc[t], y0 + i * step
        a, b = r["raw_vs_average_pct"], r["vs_average_pct"]
        ax.text(0, y - 0.55, name(t), va="center", fontsize=name_pt, **HEAD)
        ax.text(0, y + 1.25, f"typically {num(r['typical_lease'])} years left", va="center", fontsize=pt, color=C["text_2"])
        ax.plot([X(a), X(b)], [y, y], color=C["over_line"], lw=4, zorder=2)
        ax.scatter([X(a)], [y], s=230, fc=C["background"], ec=C["text"], lw=2.2, zorder=3); ax.scatter([X(b)], [y], s=230, fc=C["text"], ec=C["text"], lw=2.2, zorder=4)
        ax.text(X(a) - 1.0, y, signed(a), ha="right", va="center", fontsize=SUBHEAD["slides"], color=C["text_2"])
        ax.text(X(b) + 1.0, y, signed(b), ha="left", va="center", fontsize=SUBHEAD["slides"], **STRONG)
        if i == 0:                                                     # name the two dots once, on the first row
            ax.text(X(a) + 0.3, y - 1.75, "Raw price", ha="right", va="center", fontsize=pt, color=C["text_2"])
            ax.text(X(b) - 0.3, y - 1.75, "Same flat", ha="left", va="center", fontsize=pt, **STRONG)
    save(fig, out("slides", "06_same_flat.svg"))


def same_flat(kind):
    """The report: all 26 towns, the three in the title dark and bold."""
    phone, step, top = kind == "phone", 1.62 if kind == "report" else 1.7, 2.7
    fig, ax, w, h, pt = canvas(kind, (top + 25 * step + 0.9) * SIZES[kind][1] / 72)
    cols = [(w - 3.6, "Same flat", "vs_average_pct"), (w, "Lease", "typical_lease")] if phone else [(w - 13.2, "Raw price", "raw_vs_average_pct"), (w - 6.8, "Same flat", "vs_average_pct"), (w, "Typical lease", "typical_lease")]
    left, right = (9.3, w - 9.0) if phone else (10.2, w - 19.0)
    lo, hi = SAME[["raw_vs_average_pct", "vs_average_pct"]].min().min() - 2, SAME[["raw_vs_average_pct", "vs_average_pct"]].max().max() + 2
    X = lambda v: left + (v - lo) / (hi - lo) * (right - left)
    ax.plot([X(0)] * 2, [top - 0.9, top + 25 * step + 0.7], color=C["over_line"], lw=0.9)
    ax.text(X(0), 0.7, "Average town" if not phone else "Average", ha="center", va="center", fontsize=pt, color=C["text_2"])
    for x, text, _ in cols:
        ax.text(x, 0.7, text, ha="right", va="center", fontsize=pt, color=C["text_2"])
    dot = 26
    for i, (t, r) in enumerate(SAME.sort_values("vs_average_pct").iterrows()):
        y, lead = top + i * step, t in NAMED
        tone, line = C["text"] if lead else C["over_line"], dict(color=C["text"], **STRONG) if lead else dict(color=C["text_2"])
        ax.plot([0, w], [y + step / 2] * 2, color=C["rule"], lw=0.5, zorder=0)
        ax.text(0, y, name(t), va="center", fontsize=pt, **line)
        a, b = r["raw_vs_average_pct"], r["vs_average_pct"]
        ax.plot([X(a), X(b)], [y, y], color=tone, lw=1.6 if lead else 1.1, zorder=2)
        ax.scatter([X(a)], [y], s=dot, fc=C["panel"], ec=tone, lw=1.2, zorder=3); ax.scatter([X(b)], [y], s=dot, fc=tone, ec=tone, lw=1.2, zorder=4)
        for x, _, k in cols:
            ax.text(x, y, f"{num(r[k])}" + ("" if phone else " years") if k == "typical_lease" else signed(r[k]), ha="right", va="center", fontsize=pt, **line)
    save(fig, out(kind, "06_same_flat.svg"))


# ---- slide 7: price against distance -----------------------------------------------------------
def distance(kind):
    """Only the towns the story uses are named: the six on a shortlist, and four it mentions."""
    phone, slide = kind == "phone", kind == "slides"
    d = pd.read_csv(ROOT / "data/processed/distance.csv").set_index("town")
    (width, pt), height = SIZES[kind], {"slides": 4.72, "report": 2.45, "phone": 3.5}[kind]
    fig = plt.figure(figsize=(width, height))
    l, b = pt * 5.3 / 72 / width, pt * 3.2 / 72 / height
    ax = fig.add_axes([l, b, 1 - l, 1 - b - pt * 1.8 / 72 / height])
    ax.set_xlim(0, 23); ax.set_ylim(4.6, 10.7)
    b1, b0 = np.polyfit(d["km"], np.log(d["same_flat_psm"]), 1)
    assert abs(np.expm1(b1) * 100 - V["distance_pct_per_km"]) < 0.01
    x = np.linspace(0.4, 20.3, 60)
    ax.plot(x, np.exp(b0 + b1 * x) / 1000, color=C["text"], lw=2.6 if slide else 1.6, zorder=1)
    # where each name sits: ems right of and above its dot, alignment, and whether a thin line joins them
    story = {"BEDOK": (-0.7, -0.6, "right", 0), "ANG MO KIO": (0.7, 0.1, "left", 0), "SENGKANG": (-0.7, 0, "right", 0), "BUKIT PANJANG": (-0.7, -1.0, "right", 0), "JURONG WEST": (-0.6, 3.6, "center", 1),
             "WOODLANDS": (1.2, 1.3, "center", 0), "SEMBAWANG": (0.8, 0, "left", 0), "CHOA CHU KANG": (-0.6, -1.4, "left", 0), "YISHUN": (-2.6, -1.6, "center", 1), "PUNGGOL": (-0.4, -2.8, "center", 1)}
    if phone:
        story = {t: story[t] for t in ("BEDOK", "ANG MO KIO", "SENGKANG", "BUKIT PANJANG", "CHOA CHU KANG")} | {"WOODLANDS": (0.3, 1.9, "center", 0), "CHOA CHU KANG": (-0.3, -2.0, "center", 0)}
    else:
        assert set(story) == {r["town"] for r in V["buyer_shortlists"]} | {"BEDOK", "ANG MO KIO", "SENGKANG", "BUKIT PANJANG"}
    named, dot = d.index.isin(list(story)), 85 if slide else 26
    ax.scatter(d.loc[~named, "km"], d.loc[~named, "same_flat_psm"] / 1000, s=dot * 0.8, fc=C["over_dot"], ec="none", zorder=2)
    ax.scatter(d.loc[named, "km"], d.loc[named, "same_flat_psm"] / 1000, s=dot, fc=C["text"], ec=C["background"], lw=0.8, zorder=3)
    labels = []
    for t, (dx, dy, ha, joined) in story.items():
        at = (d.loc[t, "km"], d.loc[t, "same_flat_psm"] / 1000)
        if joined:
            ax.annotate("", at, (dx * pt * 0.75, (dy - 0.65 * np.sign(dy)) * pt), textcoords="offset points", arrowprops=dict(arrowstyle="-", color=C["over_line"], lw=0.8, shrinkA=0, shrinkB=3), zorder=1)
        labels.append(ax.annotate(name(t), at, (dx * pt, dy * pt), textcoords="offset points", ha=ha, va="center", fontsize=pt))
    ax.text(11.4 if not phone else 6.0, 8.8 if not phone else 9.6, f"About {abs(V['distance_pct_per_km']):.0f}% less for each km", fontsize=SUBHEAD[kind], ha="left", va="center", **STRONG)
    ax.set_xticks([0, 5, 10, 15, 20]); ax.set_xticklabels(["0", "5", "10", "15", "20 km"])
    ax.set_yticks([6, 8, 10]); ax.set_yticklabels([f"S${v},000" for v in ax.get_yticks()])
    ax.tick_params(labelsize=pt, pad=pt * 0.4)
    ax.text(-l / (1 - l), 1.02, "Price per sqm for the same flat", transform=ax.transAxes, fontsize=pt, color=C["text_2"], va="bottom")
    ax.set_xlabel("Straight-line distance to Raffles Place", fontsize=pt, labelpad=pt * 0.3)
    # no name may touch a dot or the line
    fig.draw_without_rendering(); r = fig.canvas.get_renderer()
    dots, line = ax.transData.transform(np.column_stack([d["km"], d["same_flat_psm"] / 1000])), ax.transData.transform(np.column_stack([x, np.exp(b0 + b1 * x) / 1000]))
    radius = (dot / np.pi) ** 0.5 * fig.dpi / 72
    fine = np.column_stack([np.interp(np.linspace(0, 59, 1500), range(60), line[:, k]) for k in (0, 1)])
    for t in labels:
        box = t.get_window_extent(r)
        for pts, pad, what in ((dots, radius * 0.8, "a dot"), (fine, 1.5, "the line")):
            hit = (pts[:, 0] > box.x0 - pad) & (pts[:, 0] < box.x1 + pad) & (pts[:, 1] > box.y0 + 1 - pad) & (pts[:, 1] < box.y1 - 1 + pad)
            if hit.any():
                PROBLEMS.append(f"{kind} distance: '{t.get_text()}' touches {what}")
    save(fig, out(kind, "07_distance.svg"))


if __name__ == "__main__":
    lease_clock("slides")
    split("wide")
    same_flat_three()
    for k in ("slides", "report", "phone"):
        for chart in (split, slopes, empty_corner, signature, distance):
            chart(k)
    same_flat("report"); same_flat("phone")
    map_and_five(); map_alone("report"); map_alone("phone")
    signature_alone()
    assert not PROBLEMS, "labels to fix:\n  " + "\n  ".join(PROBLEMS)
