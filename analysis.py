"""
HDB resale market brief: analysis (redesign brief, December 2026).

Run from the project folder:    python analysis.py

Reads : data/raw/*.csv, data/raw/*.geojson   (data.gov.sg downloads, never edited)
Writes: data/processed/*.csv                 tables behind the charts, text and dashboard
        data/processed/key_numbers.json      every number the text is allowed to quote,
                                             each with its source file and code line

Question: with my budget and my age, which towns sell flats I can afford that also have
enough lease left, how much space do I get, and how has that changed since 2017?

Every sale falls into exactly one of three groups:
  FITS         price within budget and lease long enough
  SHORT LEASE  price within budget, lease too short
  OVER BUDGET  price above budget
"""
from __future__ import annotations

import inspect
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

ROOT = Path(__file__).resolve().parent
PROCESSED = ROOT / "data" / "processed"
PROCESSED.mkdir(exist_ok=True)

# ----------------------------------------------------------------------------
# 1. Settings and assumptions
# ----------------------------------------------------------------------------
NOW_START, NOW_END = "2025-12", "2026-11"   # "the past 12 months": last 12 COMPLETE months
NOW, THEN = "now", "2017"                   # the only two periods ever compared
MIN_SALES = 20             # ASSUMPTION: a town x type x period needs 20+ sales
REF_TYPE = "4 ROOM"
AGE_TARGET = 95            # CPF/HDB yardstick: lease should last to the youngest buyer's 95th year
BUDGET, AGE = 600_000, 30  # ILLUSTRATIVE worked example
LEASE_NEEDED = AGE_TARGET - AGE             # 65 years
BUDGETS = (500_000, 600_000, 700_000, 800_000)      # sensitivity
LEASES = (55, 60, 65, 70)                           # sensitivity, years (ages 40, 35, 30, 25)
# ILLUSTRATIVE buyers for "what to do": label -> (budget, age). Chosen from the sensitivity
# grid before their results were looked at.
BUYERS = {"A": (600_000, 30), "B": (500_000, 40), "C": (800_000, 25)}
DRAWS = 2000               # bootstrap resamples, fixed seeds
# Raffles Place MRT station, from Wikipedia (read 23 Dec 2026). Checked below: it falls
# inside URA's Downtown Core.
RAFFLES = (103.85139, 1.28389)
# Prices are NOMINAL throughout: not adjusted for inflation.

# ----------------------------------------------------------------------------
# 2. Load, convert, check
# ----------------------------------------------------------------------------
files = sorted((ROOT / "data" / "raw").glob("*.csv"))
assert len(files) == 1, "expected exactly one CSV in data/raw"
RAW = f"data/raw/{files[0].name}"
df = pd.read_csv(files[0], dtype=str, keep_default_na=False)
df["area"] = pd.to_numeric(df["floor_area_sqm"])
df["price"] = pd.to_numeric(df["resale_price"])
df["psm"] = df["price"] / df["area"]
lease = df["remaining_lease"].str.extract(r"^(\d+) years?(?: (\d+) months?)?$")
assert lease[0].notna().all(), "a remaining_lease value did not parse"
df["lease_m"] = lease[0].astype(int) * 12 + lease[1].fillna("0").astype(int)   # whole months
df["lease_10"] = df["lease_m"] / 120                                           # unit: 10 years
df["storey_band"] = (df["storey_range"].str[:2].astype(int) - 1) / 3           # 0 = floors 01-03
# Block identity is used in memory only (for honest ranges) and never written to any file.
df["block_id"] = pd.factorize(df["town"] + "|" + df["block"] + "|" + df["street_name"])[0]
df["street_id"] = pd.factorize(df["town"] + "|" + df["street_name"])[0]
df["period"] = np.select([df["month"].between(NOW_START, NOW_END), df["month"].str[:4] == "2017"],
                         [NOW, THEN], default="")
assert df["month"].max() == "2026-12", "newer data: move the 12-month window and re-check"
assert (df[["area", "price"]] > 0).all().all()
for p in (NOW, THEN):
    assert df.loc[df["period"] == p, "month"].nunique() == 12
TOWNS = sorted(df["town"].unique())
four = df[(df["flat_type"] == REF_TYPE) & (df["period"] != "")]


def groups(data, budget, lease_years):
    """0 = FITS, 1 = SHORT LEASE, 2 = OVER BUDGET. Exactly one per sale."""
    within = data["price"].to_numpy() <= budget
    long_enough = data["lease_m"].to_numpy() >= lease_years * 12
    return np.where(~within, 2, np.where(long_enough, 0, 1))


# ----------------------------------------------------------------------------
# 3. The key-number recorder and the block bootstrap
# ----------------------------------------------------------------------------
NUMBERS: dict[str, dict] = {}


def record(name, value, unit, source):
    """Save one quotable number with its source file and the line that made it."""
    line = inspect.currentframe().f_back.f_lineno
    if isinstance(value, (float, np.floating)):
        value = round(float(value), 4)
    elif isinstance(value, np.integer):
        value = int(value)
    assert name not in NUMBERS, f"key number {name} recorded twice"
    NUMBERS[name] = {"value": value, "unit": unit, "source": source, "code": f"analysis.py:{line}"}
    return value


def key(town):
    return town.lower().replace("/", "_").replace(" ", "_")


@lru_cache(maxsize=80)
def block_draws(n_blocks, seed, draws):
    """How many times each block is drawn, per resample. Same seed, same draws, so reuse them."""
    return np.random.default_rng(seed).multinomial(n_blocks, np.full(n_blocks, 1 / n_blocks), size=draws)


def block_shares(data, flags, seed=0, draws=DRAWS):
    """Bootstrap shares by drawing whole BLOCKS (a block comes with all its sales or none).

    flags: one column of 0/1 per share wanted. Returns draws x columns, in %."""
    ids, inverse = np.unique(data["block_id"], return_inverse=True)
    totals = np.zeros((len(ids), flags.shape[1] + 1))
    np.add.at(totals, inverse, np.column_stack([np.ones(len(data)), flags]))
    sums = block_draws(len(ids), seed, draws).astype(float) @ totals     # float: fast matrix product
    return sums[:, 1:] / sums[:, :1] * 100


def ci(draws):
    return tuple(np.percentile(draws, [2.5, 97.5]))


# ----------------------------------------------------------------------------
# 4. Headline shares for the worked example, and the sensitivity table
# ----------------------------------------------------------------------------
record("first_month", df["month"].min(), "month", RAW)
record("latest_month", df["month"].max(), "month (incomplete, not used)", RAW)
record("sales_total_file", len(df), "sales in the file", RAW)
record("example_budget", BUDGET, "S$ (illustrative)", "analysis.py")
record("example_age", AGE, "years old (illustrative)", "analysis.py")
record("example_lease_needed", LEASE_NEEDED, "years", "analysis.py")
record("min_sales_rule", MIN_SALES, "sales (assumption)", "analysis.py")
record("bootstrap_draws", DRAWS, "resamples (setting)", "analysis.py")

rows = []
for p in (NOW, THEN):
    d = four[four["period"] == p]
    for budget in BUDGETS:
        for years in LEASES:
            g = groups(d, budget, years)
            flags = np.column_stack([g == 0, g != 2]).astype(float)
            fit_lo, fit_hi = ci(block_shares(d, flags[:, :1]))
            rows.append({"period": p, "budget": budget, "lease_needed": years, "sales": len(d),
                         "fits": int((g == 0).sum()), "short_lease": int((g == 1).sum()),
                         "over_budget": int((g == 2).sum()),
                         "fits_pct": (g == 0).mean() * 100, "within_budget_pct": (g != 2).mean() * 100,
                         "fits_lo": fit_lo, "fits_hi": fit_hi})
sens = pd.DataFrame(rows)
assert (sens[["fits", "short_lease", "over_budget"]].sum(axis=1) == sens["sales"]).all()
sens.round(3).to_csv(PROCESSED / "sensitivity.csv", index=False)
SRC_SENS = "data/processed/sensitivity.csv"

for p in (NOW, THEN):
    d = four[four["period"] == p]
    g = groups(d, BUDGET, LEASE_NEEDED)
    boot = block_shares(d, np.column_stack([g != 2, g == 0]).astype(float))
    record(f"sales_{p}", len(d), "4-room sales", SRC_SENS)
    record(f"blocks_{p}", d["block_id"].nunique(), "blocks with a 4-room sale", RAW)
    for j, (name, mask) in enumerate((("within", g != 2), ("fits", g == 0))):
        record(f"{name}_n_{p}", int(mask.sum()), "4-room sales", SRC_SENS)
        record(f"{name}_pct_{p}", mask.mean() * 100, "% of 4-room sales", SRC_SENS)
        lo, hi = ci(boot[:, j])
        record(f"{name}_lo_{p}", lo, "%, 95% low, whole blocks", RAW)
        record(f"{name}_hi_{p}", hi, "%, 95% high, whole blocks", RAW)
    record(f"short_n_{p}", int((g == 1).sum()), "4-room sales", SRC_SENS)
    record(f"short_pct_{p}", (g == 1).mean() * 100, "% of 4-room sales", SRC_SENS)
    record(f"short_of_within_pct_{p}", (g == 1).sum() / (g != 2).sum() * 100,
           "% of within-budget sales that miss on lease", SRC_SENS)
    record(f"lease_ok_any_price_pct_{p}", (d["lease_m"] >= LEASE_NEEDED * 12).mean() * 100,
           "% of 4-room sales with 65+ years, any price", RAW)
    record(f"typical_price_{p}", d["price"].median(), "S$, median 4-room", RAW)
    record(f"typical_area_{p}", d["area"].median(), "sqm, median 4-room", RAW)
    record(f"typical_psm_{p}", d["psm"].median(), "S$/sqm, median 4-room", RAW)
    record(f"typical_lease_{p}", d["lease_m"].median() / 12, "years, median 4-room", RAW)
    fit = d[g == 0]
    short = d[g == 1]
    record(f"fit_typical_area_{p}", fit["area"].median(), "sqm, median of sales that fit", RAW)
    record(f"short_typical_area_{p}", short["area"].median(), "sqm, median of short-lease sales", RAW)
record("psm_change_pct", (NUMBERS["typical_psm_now"]["value"] / NUMBERS["typical_psm_2017"]["value"] - 1) * 100,
       "%, 2017 to past 12 months, nominal", RAW)
record("sensitivity", sens.round(4).to_dict("records"), "table", SRC_SENS)

# The change from 2017, drawing each block with its sales in BOTH periods together.
ids, inv = np.unique(four["block_id"], return_inverse=True)
g_all = groups(four, BUDGET, LEASE_NEEDED)
tot = np.zeros((len(ids), 4))
is_now = (four["period"] == NOW).to_numpy()
np.add.at(tot, inv, np.column_stack([is_now, is_now & (g_all == 0), ~is_now, ~is_now & (g_all == 0)]))
w = np.random.default_rng(1).multinomial(len(ids), np.full(len(ids), 1 / len(ids)), size=DRAWS) @ tot
lo, hi = ci((w[:, 1] / w[:, 0] - w[:, 3] / w[:, 2]) * 100)
record("fits_change_points", NUMBERS["fits_pct_now"]["value"] - NUMBERS["fits_pct_2017"]["value"],
       "percentage points", SRC_SENS)
record("fits_change_lo", lo, "points, 95% low, whole blocks", RAW)
record("fits_change_hi", hi, "points, 95% high, whole blocks", RAW)

# ----------------------------------------------------------------------------
# 5. The signature table: three groups by town
# ----------------------------------------------------------------------------
TOWN_BOOT: dict[tuple, np.ndarray] = {}
BUDGET_BOOT: dict[tuple, np.ndarray] = {}      # the same resamples, for "in budget" whatever the lease


def town_table(period, budget, years, keep=False):
    out = []
    for i, t in enumerate(TOWNS):
        d = four[(four["period"] == period) & (four["town"] == t)]
        g = groups(d, budget, years)
        row = {"period": period, "town": t, "sales": len(d), "fits": int((g == 0).sum()),
               "short_lease": int((g == 1).sum()), "over_budget": int((g == 2).sum()),
               "blocks": d["block_id"].nunique(), "shown": len(d) >= MIN_SALES}
        if row["shown"]:
            boot = block_shares(d, np.column_stack([g == 0, g != 2]).astype(float), seed=100 + i)
            TOWN_BOOT[period, budget, years, t] = boot[:, 0]
            BUDGET_BOOT[period, budget, t] = boot[:, 1]
            row |= {"fits_pct": row["fits"] / len(d) * 100,
                    "within_pct": (g != 2).mean() * 100}
            row["fits_lo"], row["fits_hi"] = ci(boot[:, 0])
            row["within_lo"], row["within_hi"] = ci(boot[:, 1])
            if row["fits"] == 0:
                # Resampling zeros only ever gives zero, so use an exact limit instead: the
                # largest share of BLOCKS with a match that would still show none 1 time in 20.
                row["fits_hi"] = (1 - 0.05 ** (1 / row["blocks"])) * 100
            f = d[g == 0]
            if len(f):
                row |= {"fit_price": f["price"].median(), "fit_area": f["area"].median(),
                        "fit_lease": f["lease_m"].median() / 12}
        out.append(row)
    return pd.DataFrame(out).sort_values(["fits_pct", "within_pct"], ascending=False, na_position="last")


def clearly_more(case, a, b):
    """True if the 95% range of (share in a minus share in b) stays above zero."""
    return bool(np.percentile(TOWN_BOOT[(*case, a)] - TOWN_BOOT[(*case, b)], 2.5) > 0)


def share_gap(case, a, b):
    d = TOWN_BOOT[(*case, a)] - TOWN_BOOT[(*case, b)]
    return ci(d)


tables = {p: town_table(p, BUDGET, LEASE_NEEDED) for p in (NOW, THEN)}
pd.concat(tables.values()).round(3).to_csv(PROCESSED / "town_groups_4room.csv", index=False)
SRC_TOWN = "data/processed/town_groups_4room.csv"
now_t = tables[NOW].set_index("town")
then_t = tables[THEN].set_index("town")
case = (NOW, BUDGET, LEASE_NEEDED)

shown = now_t[now_t["shown"]]
record("towns_shown_now", len(shown), "towns with 20+ 4-room sales", SRC_TOWN)
record("towns_none_fit_now", list(shown.index[shown["fits"] == 0]), "towns with no sale that fits", SRC_TOWN)
record("towns_none_fit_2017", list(then_t.index[then_t["shown"] & (then_t["fits"] == 0)]),
       "towns with no sale that fits", SRC_TOWN)
for t in ("BEDOK", "ANG MO KIO", "WOODLANDS", "CHOA CHU KANG", "SEMBAWANG", "JURONG WEST"):
    for col, unit in (("sales", "4-room sales"), ("fits", "sales that fit"), ("short_lease", "sales, lease too short"),
                      ("fits_pct", "%"), ("fits_lo", "%, 95% low"), ("fits_hi", "%, 95% high"),
                      ("within_pct", "%"), ("within_lo", "%, 95% low"), ("within_hi", "%, 95% high")):
        record(f"{key(t)}_{col}_now", now_t.loc[t, col], unit, SRC_TOWN)
    record(f"{key(t)}_within_now", int(now_t.loc[t, "sales"] - now_t.loc[t, "over_budget"]), "sales in budget", SRC_TOWN)
top = list(shown.index)
record("fit_top_towns", top[:6], "towns, highest share that fits first", SRC_TOWN)
for a, b in ((top[0], top[1]), (top[0], top[2]), (top[1], top[2]), (top[2], top[3]), (top[3], top[4])):
    lo, hi = share_gap(case, a, b)
    record(f"gap_{key(a)}_{key(b)}", [round(float(lo), 2), round(float(hi), 2)],
           "points, 95% range of the difference in share that fits", RAW)
# How long is the lease of in-budget sales where nothing fits, and of dearer sales there?
for t in ("BEDOK", "ANG MO KIO"):
    d = four[(four["period"] == NOW) & (four["town"] == t)]
    inb = d[d["price"] <= BUDGET]
    long_ = d[d["lease_m"] >= LEASE_NEEDED * 12]
    record(f"{key(t)}_in_budget_typical_lease", inb["lease_m"].median() / 12, "years, median", RAW)
    record(f"{key(t)}_in_budget_longest_lease", inb["lease_m"].max() / 12, "years, longest", RAW)
    record(f"{key(t)}_long_lease_n", len(long_), "4-room sales with 65+ years, any price", RAW)
    record(f"{key(t)}_long_lease_cheapest", long_["price"].min(), "S$, cheapest with 65+ years", RAW)

# How close to the line is the "none" in Bedok and Ang Mo Kio?
for t in ("BEDOK", "ANG MO KIO"):
    d = four[(four["period"] == NOW) & (four["town"] == t)]
    record(f"{key(t)}_near_miss", {f"{b}/{y}": int((groups(d, b, y) == 0).sum())
           for b, y in ((600_000, 60), (600_000, 55), (620_000, 65), (650_000, 65), (700_000, 65), (800_000, 65))},
           "sales that would fit at other budgets / lease needs", RAW)

# Which towns lead under every sensitivity setting? (leader plus towns tied with it)
lead = {}
for budget in BUDGETS:
    for years in LEASES:
        t_ = town_table(NOW, budget, years).set_index("town")
        order = list(t_.index[t_["shown"] & (t_["fits"] > 0)])
        c = (NOW, budget, years)
        lead[f"{budget}/{years}"] = {"towns": [order[0]] + [u for u in order[1:] if not clearly_more(c, order[0], u)],
                                     "woodlands_pct": round(float(t_.loc["WOODLANDS", "fits_pct"]), 1),
                                     "choa_chu_kang_pct": round(float(t_.loc["CHOA CHU KANG", "fits_pct"]), 1),
                                     "towns_none_fit": int((t_["shown"] & (t_["fits"] == 0)).sum())}
record("leaders_by_setting", lead, "budget/lease needed: leading towns, past 12 months", RAW)

# A fairer 2017 comparison. S$600,000 is the same dollar amount in both years, but prices
# rose in between. So also set the budget at each period's own typical (median) 4-room price:
# about half of sales are then within budget in both periods, and what is left is the lease.
# In every resample the typical price is worked out again, so the range allows for that too.
_ids, _inv = np.unique(four["block_id"], return_inverse=True)
_side = {}
for p in (NOW, THEN):
    keep = (four["period"] == p).to_numpy()
    order = np.argsort(four["price"].to_numpy()[keep], kind="stable")
    _side[p] = (four["price"].to_numpy()[keep][order], _inv[keep][order],
                four["lease_m"].to_numpy()[keep][order] >= LEASE_NEEDED * 12)
_draws = {NOW: [], THEN: []}
for w_ in block_draws(len(_ids), 2, DRAWS):          # a block brings its sales in both periods
    for p, (price_, block_, long_) in _side.items():
        weight = w_[block_]
        cum = np.cumsum(weight)
        budget_ = price_[np.searchsorted(cum, cum[-1] / 2)]
        _draws[p].append((weight * ((price_ <= budget_) & long_)).sum() / cum[-1] * 100)
_draws = {p: np.array(x) for p, x in _draws.items()}
for p in (NOW, THEN):
    d = four[four["period"] == p]
    g = groups(d, d["price"].median(), LEASE_NEEDED)
    record(f"typical_budget_fits_n_{p}", int((g == 0).sum()), "4-room sales", RAW)
    record(f"typical_budget_fits_pct_{p}", (g == 0).mean() * 100,
           "% of 4-room sales that fit when budget = that period's typical price", RAW)
    lo, hi = ci(_draws[p])
    record(f"typical_budget_fits_lo_{p}", lo, "%, 95% low, whole blocks", RAW)
    record(f"typical_budget_fits_hi_{p}", hi, "%, 95% high, whole blocks", RAW)
    record(f"typical_budget_within_pct_{p}", (g != 2).mean() * 100, "% within that budget", RAW)
# Why the fairer share fell: how many sales at or below, and above, the typical price still had 65+ years.
for p in (NOW, THEN):
    d = four[four["period"] == p]
    for side, part in (("low", d[d["price"] <= d["price"].median()]), ("high", d[d["price"] > d["price"].median()])):
        long_part = (part["lease_m"] >= LEASE_NEEDED * 12).to_numpy().astype(float)
        record(f"{side}_price_long_lease_n_{p}", int(long_part.sum()), "4-room sales with 65+ years left", RAW)
        record(f"{side}_price_long_lease_pct_{p}", long_part.mean() * 100,
               f"% with 65+ years left, of 4-room sales {'at or below' if side == 'low' else 'above'} that period's typical price", RAW)
        lo, hi = ci(block_shares(part, long_part[:, None]))
        record(f"{side}_price_long_lease_lo_{p}", lo, "%, 95% low, whole blocks", RAW)
        record(f"{side}_price_long_lease_hi_{p}", hi, "%, 95% high, whole blocks", RAW)
record("typical_budget_change_points", NUMBERS["typical_budget_fits_pct_now"]["value"]
       - NUMBERS["typical_budget_fits_pct_2017"]["value"], "percentage points", RAW)
lo, hi = ci(_draws[NOW] - _draws[THEN])
record("typical_budget_change_lo", lo, "points, 95% low, whole blocks", RAW)
record("typical_budget_change_hi", hi, "points, 95% high, whole blocks", RAW)
record("typical_price_change_pct", (NUMBERS["typical_price_now"]["value"]
       / NUMBERS["typical_price_2017"]["value"] - 1) * 100, "%, typical 4-room price, nominal", RAW)

# ----------------------------------------------------------------------------
# 6. Same-flat regression, one model per period
#    log(price per sqm) = town + flat type + lease + storey + month + error
# ----------------------------------------------------------------------------
FORMULA = ("np.log(psm) ~ C(town) + C(flat_type, Treatment('4 ROOM')) "
           "+ lease_10 + storey_band + C(month)")


def fit_model(data, formula=FORMULA, cluster=None):
    ols = smf.ols(formula, data=data)
    assert np.linalg.matrix_rank(ols.exog) == ols.exog.shape[1], f"rank-deficient: {formula}"
    if cluster is None:
        return ols.fit(cov_type="HC3")
    return ols.fit(cov_type="cluster", cov_kwds={"groups": data[cluster].to_numpy()})


def contrast_matrix(model):
    """One row per town: its coefficient minus the average of all town coefficients."""
    names = list(model.params.index)
    L = np.zeros((len(TOWNS), len(names)))
    for j, t in enumerate(TOWNS):
        col = f"C(town)[T.{t}]"
        if col in names:
            L[:, names.index(col)] -= 1 / len(TOWNS)
            L[j, names.index(col)] += 1
    return L


def town_effects(model):
    L = contrast_matrix(model)
    est = L @ model.params.to_numpy()
    se = np.sqrt(np.einsum("ij,jk,ik->i", L, model.cov_params().to_numpy(), L))
    return pd.DataFrame({"log_effect": est, "se": se}, index=pd.Index(TOWNS, name="town"))


def same_flat_gap(model, cheaper, dearer):
    """Same-flat price gap in %, with a 95% range."""
    L = contrast_matrix(model)
    r = L[TOWNS.index(dearer)] - L[TOWNS.index(cheaper)]
    est, se = r @ model.params.to_numpy(), np.sqrt(r @ model.cov_params().to_numpy() @ r)
    return np.expm1([est, est - 1.96 * se, est + 1.96 * se]) * 100


ref = four[four["period"] == NOW]
LEASE_REF, STOREY_REF = ref["lease_10"].median(), ref["storey_band"].median()
record("ref_flat_lease_years", LEASE_REF * 10, "years (assumption: median 4-room, past 12 months)", RAW)
record("ref_flat_floor", STOREY_REF * 3 + 2, "floor (assumption: median 4-room, past 12 months)", RAW)


def reference_psm(model, data):
    """Price per sqm of ONE identical 4-room flat in every town, sold in an average month."""
    b = model.params
    base = b["Intercept"] + b["lease_10"] * LEASE_REF + b["storey_band"] * STOREY_REF
    base += sum(s * b.get(f"C(month)[T.{m}]", 0.0) for m, s in data["month"].value_counts(normalize=True).items())
    return pd.Series({t: np.exp(base + b.get(f"C(town)[T.{t}]", 0.0)) for t in TOWNS})


hc3, blockse, same_psm = {}, {}, {}
for p in (NOW, THEN):
    data = df[df["period"] == p]
    hc3[p], blockse[p] = fit_model(data), fit_model(data, cluster="block_id")
    same_psm[p] = reference_psm(hc3[p], data)
data_now = df[df["period"] == NOW]
street_model = fit_model(data_now, cluster="street_id")

# Raw price per sqm by town (4-room median), ranked only where there are 20+ sales
raw_psm = {p: four[four["period"] == p].groupby("town")["psm"].median()
           .where(four[four["period"] == p].groupby("town").size() >= MIN_SALES) for p in (NOW, THEN)}
eff, eff_block = town_effects(hc3[NOW]), town_effects(blockse[NOW])
rank_t = pd.DataFrame({"raw_psm": raw_psm[NOW], "same_flat_psm": same_psm[NOW]}).dropna()
rank_t["raw_rank"] = rank_t["raw_psm"].rank(method="min").astype(int)
rank_t["same_flat_rank"] = rank_t["same_flat_psm"].rank(method="min").astype(int)
rank_t["places"] = rank_t["raw_rank"] - rank_t["same_flat_rank"]
med = four[four["period"] == NOW].groupby("town")
rank_t["typical_lease"] = med["lease_m"].median() / 12
rank_t["typical_price"] = med["price"].median()
rank_t["typical_area"] = med["area"].median()
rank_t["vs_average_pct"] = np.expm1(eff["log_effect"]) * 100
for label, e in (("block", eff_block), ("hc3", eff)):
    rank_t[f"lo_{label}"] = np.expm1(e["log_effect"] - 1.96 * e["se"]) * 100
    rank_t[f"hi_{label}"] = np.expm1(e["log_effect"] + 1.96 * e["se"]) * 100
# raw price on the same footing: % against the average town, before making the flats the same
raw_log = np.log(raw_psm[NOW])
rank_t["raw_vs_average_pct"] = np.expm1(raw_log - raw_log.mean()) * 100
rank_t["same_flat_change_pct"] = (same_psm[NOW] / same_psm[THEN] - 1) * 100
rank_t["raw_change_pct"] = (raw_psm[NOW] / raw_psm[THEN] - 1) * 100
rank_t = rank_t.sort_values("same_flat_psm")
rank_t.round(3).to_csv(PROCESSED / "town_same_flat.csv")
SRC_RANK = "data/processed/town_same_flat.csv"

m = hc3[NOW]
record("model_sales_now", int(m.nobs), "sales, all flat types, past 12 months", RAW)
record("model_r2_pct_now", m.rsquared * 100, "% of variation explained", RAW)
COEF = []
labels = {"lease_10": "10 more years of lease left", "storey_band": "3 floors higher"}
labels |= {f"C(flat_type, Treatment('4 ROOM'))[T.{t}]": f"{t.capitalize()} instead of 4 room"
           for t in sorted(data_now["flat_type"].unique()) if t != REF_TYPE}
for term, label in labels.items():
    b = m.params[term]
    COEF.append({"term": label, "effect_pct": np.expm1(b) * 100} | {
        f"{end}_{n}": np.expm1(b + s * 1.96 * mod.bse[term]) * 100
        for n, mod in (("block", blockse[NOW]), ("hc3", m)) for end, s in (("lo", -1), ("hi", 1))})
pd.DataFrame(COEF).round(3).to_csv(PROCESSED / "model_coefficients.csv", index=False)
SRC_COEF = "data/processed/model_coefficients.csv"
record("coefficient_table", pd.DataFrame(COEF).round(4).to_dict("records"), "%, block and HC3 ranges", SRC_COEF)
record("effect_lease_10y_pct", COEF[0]["effect_pct"], "% per 10 years", SRC_COEF)
record("effect_3_floors_pct", COEF[1]["effect_pct"], "% per 3 floors", SRC_COEF)
record("block_vs_hc3_width", float(np.median(eff_block["se"] / eff["se"])), "times as wide", RAW)

for t in ("WOODLANDS", "CHOA CHU KANG", "SEMBAWANG", "JURONG WEST", "JURONG EAST", "BEDOK", "ANG MO KIO"):
    for col, unit in (("raw_rank", "raw price rank, 1 = cheapest per sqm"), ("same_flat_rank", "same-flat rank"),
                      ("typical_lease", "years, median 4-room"), ("vs_average_pct", "% vs average town, same flat"),
                      ("raw_vs_average_pct", "% vs average town, raw price per sqm")):
        record(f"{key(t)}_{col}", rank_t.loc[t, col], unit, SRC_RANK)
up, down = rank_t["places"].idxmax(), rank_t["places"].idxmin()
record("biggest_riser", up, "town, better value once flats are the same", SRC_RANK)
record("biggest_faller", down, "town, worse value once flats are the same", SRC_RANK)
record("same_flat_order", list(rank_t.index), "cheapest first", SRC_RANK)
record("rank_corr_raw_same_flat", rank_t["raw_rank"].corr(rank_t["same_flat_rank"]), "Spearman", SRC_RANK)
record("same_flat_change_min_pct", rank_t["same_flat_change_pct"].min(), "%, 2017 to past 12 months", SRC_RANK)
record("same_flat_change_max_pct", rank_t["same_flat_change_pct"].max(), "%, 2017 to past 12 months", SRC_RANK)

# Tie tests on the raw ranking (whole-block bootstrap of the medians) and on the same flat
raw_boot = {}
for i, (t, g) in enumerate(four[four["period"] == NOW].groupby("town")):
    if len(g) < MIN_SALES:
        continue
    blocks = [b.to_numpy() for _, b in g.groupby("block_id")["psm"]]
    picks = np.random.default_rng(500 + i).integers(0, len(blocks), size=(DRAWS, len(blocks)))
    raw_boot[t] = np.array([np.median(np.concatenate([blocks[j] for j in r])) for r in picks])
raw_order = list(rank_t.sort_values("raw_psm").index)
sep = lambda a, b: np.percentile(raw_boot[b] - raw_boot[a], 2.5) > 0
record("raw_order", raw_order, "cheapest per sqm first", SRC_RANK)
record("raw_leaders_tied", [raw_order[0]] + [t for t in raw_order[1:] if not sep(raw_order[0], t)],
       "cannot be told apart from the cheapest, raw price per sqm", RAW)
record("raw_neighbours_tied", sum(not sep(a, b) for a, b in zip(raw_order, raw_order[1:])),
       f"of {len(raw_order) - 1} neighbouring pairs", RAW)
sf = list(rank_t.index)
record("same_flat_leaders_tied", [sf[0]] + [t for t in sf[1:] if same_flat_gap(blockse[NOW], sf[0], t)[1] <= 0],
       "cannot be told apart from the cheapest, same flat", RAW)
for name, mod in (("block", blockse[NOW]), ("street", street_model)):
    record(f"same_flat_lead_{name}", [round(float(x), 2) for x in same_flat_gap(mod, sf[0], sf[1])],
           f"%, 2nd vs cheapest: estimate, low, high ({name}-clustered)", RAW)

rob = {}
for name, data, formula in (
        ("curved_lease", data_now, FORMULA + " + I(lease_10 ** 2)"),
        ("add_flat_model", data_now.assign(tm=data_now["flat_type"] + "/" + data_now["flat_model"]),
         "np.log(psm) ~ C(town) + C(tm) + lease_10 + storey_band + C(month)"),
        ("4room_only", data_now[data_now["flat_type"] == REF_TYPE],
         "np.log(psm) ~ C(town) + lease_10 + storey_band + C(month)")):
    other = town_effects(fit_model(data, formula)).loc[sf, "log_effect"].rank()
    rob[name] = (float(other.corr(rank_t["same_flat_rank"].astype(float))),
                 int((other - rank_t["same_flat_rank"]).abs().max()))
record("robust_min_rank_corr", min(v[0] for v in rob.values()), "Spearman vs main model", RAW)
record("robust_max_places", max(v[1] for v in rob.values()), "places", RAW)

# ----------------------------------------------------------------------------
# 7. 2017 to now: how much is price, how much is lease?
#    Take the 2017 sales and change ONE thing at a time (relies on the same-flat models).
# ----------------------------------------------------------------------------
old = four[four["period"] == THEN]
growth = old["town"].map(same_psm[NOW] / same_psm[THEN]).to_numpy()   # same flat, 2017 -> now, by town
as_months = lambda s: pd.PeriodIndex(s, freq="M").astype("int64").to_numpy()
gap_months = as_months(ref["month"]).mean() - as_months(old["month"]).mean()
record("years_between_periods", gap_months / 12, "years, average sale to average sale", RAW)
long_then = old["lease_m"].to_numpy() >= LEASE_NEEDED * 12
long_aged = old["lease_m"].to_numpy() - gap_months >= LEASE_NEEDED * 12
ageing = np.exp(-blockse[NOW].params["lease_10"] * gap_months / 120)  # an older flat is also cheaper
p0 = old["price"].to_numpy()
record("whatif_check_within_pct", (p0 * growth * ageing <= BUDGET).mean() * 100,
       "% of 2017's sales within S$600k if re-priced to now (compare with within_pct_now)", RAW)
record("whatif_check_lease_pct", long_aged.mean() * 100,
       "% of 2017's sales with 65+ years after ageing (compare with lease_ok_any_price_pct_now)", RAW)
steps = {
    "start": (p0 <= BUDGET) & long_then,
    "prices_only": (p0 * growth <= BUDGET) & long_then,
    "ageing_only": (p0 <= BUDGET) & long_aged,
    "both": (p0 * growth * ageing <= BUDGET) & long_aged,
}
assert abs(steps["start"].mean() * 100 - NUMBERS["fits_pct_2017"]["value"]) < 1e-3
for name, s in steps.items():
    if name != "start":
        record(f"whatif_{name}_pct", s.mean() * 100, "% of 2017's 4-room sales that would fit (DIAGNOSTIC: do not quote)", RAW)

# ----------------------------------------------------------------------------
# 8. Distance to Raffles Place (supporting only; straight line, not commute time)
# ----------------------------------------------------------------------------
geo_files = sorted((ROOT / "data" / "raw").glob("*.geojson"))
assert len(geo_files) == 1
GEO = f"data/raw/{geo_files[0].name}"
geo = {f["properties"]["PLN_AREA_N"]: f["geometry"] for f in json.loads(geo_files[0].read_text())["features"]}
# HDB town -> URA planning areas. 24 share a name. Two do not (judged from street names in the
# sales file; approximate): see data/processed/town_area_match.csv.
MATCH = {t: [t] for t in TOWNS} | {"KALLANG/WHAMPOA": ["KALLANG", "NOVENA"],
                                   "CENTRAL AREA": ["OUTRAM", "ROCHOR", "DOWNTOWN CORE"]}
assert all(a in geo for areas in MATCH.values() for a in areas)
KM_LAT, KM_LON = 110.574, 111.320 * np.cos(np.radians(1.35))    # km per degree near Singapore


def rings(geometry):
    polys = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    for poly in polys:
        for i, ring in enumerate(poly):
            yield (1 if i == 0 else -1), np.array([pt[:2] for pt in ring])


def centre(areas):
    """Area-weighted centre of one or more planning areas (shoelace formula)."""
    total, cx, cy = 0.0, 0.0, 0.0
    for a in areas:
        for sign, r in rings(geo[a]):
            o = r[0]
            x, y = (r - o).T
            c = x[:-1] * y[1:] - x[1:] * y[:-1]
            area = c.sum() / 2
            sx, sy = ((x[:-1] + x[1:]) * c).sum() / 6, ((y[:-1] + y[1:]) * c).sum() / 6
            k = sign * np.sign(area)
            total += k * area
            cx += k * (sx + o[0] * area)
            cy += k * (sy + o[1] * area)
    return cx / total, cy / total


def inside(point, geometry):
    hit = False
    for _, r in rings(geometry):
        x, y = r.T
        a, b = slice(None, -1), slice(1, None)
        cross = (y[a] > point[1]) != (y[b] > point[1])
        xs = (x[b][cross] - x[a][cross]) * (point[1] - y[a][cross]) / (y[b][cross] - y[a][cross]) + x[a][cross]
        hit ^= bool((point[0] < xs).sum() % 2)
    return hit


def km(p, q):
    return float(np.hypot((p[0] - q[0]) * KM_LON, (p[1] - q[1]) * KM_LAT))


assert inside(RAFFLES, geo["DOWNTOWN CORE"]), "Raffles Place should fall inside Downtown Core"
centres = {t: centre(MATCH[t]) for t in TOWNS}
log_psm = np.log(same_psm[NOW])


def distance_fit(dist, y=log_psm, towns=TOWNS):
    X = sm.add_constant(np.array([dist[t] for t in towns]))
    return sm.OLS(y.loc[towns].to_numpy(), X).fit(cov_type="HC3")


base_km = {t: km(centres[t], RAFFLES) for t in TOWNS}
main_fit = distance_fit(base_km)
per_km = lambda f: np.expm1(f.params[1]) * 100
record("distance_pct_per_km", per_km(main_fit), "% same-flat price per km from Raffles Place", RAW)
record("distance_lo", np.expm1(main_fit.params[1] - 1.96 * main_fit.bse[1]) * 100, "%, 95% low", RAW)
record("distance_hi", np.expm1(main_fit.params[1] + 1.96 * main_fit.bse[1]) * 100, "%, 95% high", RAW)
record("distance_r2_pct", main_fit.rsquared * 100, "% of the difference between towns explained", RAW)

# Test 1: drop each town in turn, and judge it against the line drawn without it.
# Test 2: move the city reference point. Test 3: move every town's own centre by about 1 km.
refs = {"RAFFLES PLACE": RAFFLES} | {a: centre([a]) for a in ("DOWNTOWN CORE", "ORCHARD", "OUTRAM", "ROCHOR", "NOVENA")}
slopes, resid = [], {t: [] for t in TOWNS}


def judge(dist):
    x_all, y_all = np.array([dist[t] for t in TOWNS]), log_psm.loc[TOWNS].to_numpy()
    for i, t in enumerate(TOWNS):
        b1, b0 = np.polyfit(np.delete(x_all, i), np.delete(y_all, i), 1)
        slopes.append(np.expm1(b1) * 100)
        resid[t].append(np.expm1(y_all[i] - b0 - b1 * x_all[i]) * 100)


ref_slopes = {}
for name, pt in refs.items():
    d_ = {t: km(centres[t], pt) for t in TOWNS}
    ref_slopes[name] = (per_km(distance_fit(d_)), distance_fit(d_).rsquared * 100)
    judge(d_)
alt = dict(base_km) | {"KALLANG/WHAMPOA": km(centre(["KALLANG"]), RAFFLES), "CENTRAL AREA": km(centre(["OUTRAM"]), RAFFLES)}
judge(alt)
n_ref = len(resid[TOWNS[0]])
rng = np.random.default_rng(7)
for _ in range(200):
    judge({t: km((centres[t][0] + rng.normal(0, 1) / KM_LON, centres[t][1] + rng.normal(0, 1) / KM_LAT), RAFFLES)
           for t in TOWNS})
dist_t = pd.DataFrame({"areas": [" + ".join(MATCH[t]).title() for t in TOWNS], "km": pd.Series(base_km),
                       "same_flat_psm": same_psm[NOW]}, index=pd.Index(TOWNS, name="town"))
R = pd.DataFrame(resid)
dist_t["vs_line_pct"] = R.iloc[0]                                 # judged by a line drawn without it
dist_t["vs_line_worst_ref"] = R.iloc[:n_ref].max()                # least cheap, any reference point
dist_t["vs_line_jitter_975"] = R.iloc[n_ref:].quantile(0.975)
dist_t["vs_line_best_ref"] = R.iloc[:n_ref].min()
dist_t["vs_line_jitter_025"] = R.iloc[n_ref:].quantile(0.025)
MARGIN = 5     # ASSUMPTION: "cheap for its distance" means at least 5% under the line in every test
dist_t["cheap_for_distance"] = (dist_t[["vs_line_worst_ref", "vs_line_jitter_975"]] < -MARGIN).all(axis=1)
dist_t["dear_for_distance"] = (dist_t[["vs_line_best_ref", "vs_line_jitter_025"]] > MARGIN).all(axis=1)
dist_t.sort_values("km").round(3).to_csv(PROCESSED / "distance.csv")
SRC_DIST = "data/processed/distance.csv"
record("distance_slope_range", [round(float(min(slopes)), 2), round(float(max(slopes)), 2)], "% per km, across every test", SRC_DIST)
record("distance_ref_slopes", {k: [round(float(a), 2), round(float(b), 1)] for k, (a, b) in ref_slopes.items()},
       "reference point: % per km, R-squared %", RAW)
record("cheap_for_distance", list(dist_t.index[dist_t["cheap_for_distance"]]), "towns, survive every test", SRC_DIST)
record("dear_for_distance", list(dist_t.index[dist_t["dear_for_distance"]]), "towns, survive every test", SRC_DIST)

match_rows = [{"hdb_town": t, "ura_planning_areas": " + ".join(a).title(),
               "match": "same name" if MATCH[t] == [t] else "approximate",
               "centre_lon": round(centres[t][0], 5), "centre_lat": round(centres[t][1], 5),
               "km_to_raffles_place": round(base_km[t], 2)} for t, a in MATCH.items()]
pd.DataFrame(match_rows).to_csv(PROCESSED / "town_area_match.csv", index=False)

# ----------------------------------------------------------------------------
# 9. Three illustrative buyers: shortlists by a fixed rule
#    Rule: rank towns (20+ sales) by share that fits. The shortlist is the leader and every
#    town that cannot be told apart from it. Nothing is added to pad the list.
# ----------------------------------------------------------------------------
SHORT = []
for label, (budget, age) in BUYERS.items():
    years = AGE_TARGET - age
    t_ = town_table(NOW, budget, years).set_index("town")
    c = (NOW, budget, years)
    order = list(t_.index[t_["shown"] & (t_["fits"] > 0)])
    leaders = [order[0]] + [u for u in order[1:] if not clearly_more(c, order[0], u)]
    pick = leaders
    d = four[four["period"] == NOW]
    g = groups(d, budget, years)
    lo, hi = ci(block_shares(d, (g == 0).astype(float)[:, None]))
    record(f"buyer_{label}", {"budget": budget, "age": age, "lease_needed": years, "fits_n": int((g == 0).sum()),
                              "fits_pct": round(float((g == 0).mean() * 100), 4), "lo": round(float(lo), 4), "hi": round(float(hi), 4),
                              "shortlist": pick}, "illustrative buyer", RAW)
    for u in pick:
        nxt = [v for v in order if v not in pick]
        SHORT.append({"buyer": label, "budget": budget, "age": age, "lease_needed": years, "town": u,
                      "sales": t_.loc[u, "sales"], "fits": t_.loc[u, "fits"],
                      "short_lease": t_.loc[u, "short_lease"], "over_budget": t_.loc[u, "over_budget"],
                      "fits_pct": t_.loc[u, "fits_pct"], "lo": t_.loc[u, "fits_lo"], "hi": t_.loc[u, "fits_hi"],
                      "clear_of_next": clearly_more(c, u, nxt[0]) if nxt else None, "next_town": nxt[0] if nxt else "",
                      "fit_price": t_.loc[u, "fit_price"], "fit_area": t_.loc[u, "fit_area"],
                      "fit_lease": t_.loc[u, "fit_lease"], "same_flat_rank": rank_t.loc[u, "same_flat_rank"],
                      "raw_rank": rank_t.loc[u, "raw_rank"], "km": base_km[u]})
short_t = pd.DataFrame(SHORT)
short_t.round(3).to_csv(PROCESSED / "buyer_shortlists.csv", index=False)
# "Close behind": not on the shortlist, but at least one shortlisted town is not clear of it.
CLOSE = []
for label, (budget, age) in BUYERS.items():
    c = (NOW, budget, AGE_TARGET - age)
    t_ = town_table(*c).set_index("town")
    pick = NUMBERS[f"buyer_{label}"]["value"]["shortlist"]
    for u in t_.index[t_["shown"] & (t_["fits"] > 0)]:
        if u not in pick and not all(clearly_more(c, w_, u) for w_ in pick):
            CLOSE.append({"buyer": label, "town": u} | {k_: (int if k_ in ("sales", "fits", "short_lease", "over_budget") else float)(t_.loc[u, k_])
                          for k_ in ("sales", "fits", "short_lease", "over_budget", "fits_pct", "fit_price", "fit_area", "fit_lease")})
record("buyer_close_behind", CLOSE, "towns close behind each shortlist", RAW)
assert [(x["buyer"], x["town"]) for x in CLOSE] == [("B", "JURONG EAST"), ("C", "SENGKANG")], "slide 8 wording"
# What each buyer would see on BUDGET ALONE, whatever the lease. Same block test, same rule:
# the leader and every town that cannot be told apart from it. At S$800,000 most sales are in
# budget in many towns, so there we only COUNT the towns with at least 95% in budget: not a tie.
for label, (budget, age) in BUYERS.items():
    t_ = town_table(NOW, budget, AGE_TARGET - age)
    t_ = t_[t_["shown"]].sort_values("within_pct", ascending=False).set_index("town")
    order, boots = list(t_.index), {t: BUDGET_BOOT[NOW, budget, t] for t in t_.index}
    close_ = [order[0]] + [u for u in order[1:] if np.percentile(boots[order[0]] - boots[u], 2.5) <= 0]
    most = [t for t in order if t_.loc[t, "within_pct"] >= 95]
    say = most if label == "C" else close_
    record(f"budget_alone_{label}", {"rule": "at least 95% of sales in budget" if label == "C" else "too close to call (block test)", "count": len(say), "all_over_pct": round(float((four.loc[four["period"] == NOW, "price"] > budget).mean() * 100), 4),
                                     "towns": [{"town": t, "sales": int(t_.loc[t, "sales"]), "within_n": int(t_.loc[t, "sales"] - t_.loc[t, "over_budget"]),
                                                "within_pct": round(float(t_.loc[t, "within_pct"]), 4)} for t in say]}, "towns on budget alone, any lease", RAW)
record("bedok_in_budget_lease_ends_age", AGE + NUMBERS["bedok_in_budget_typical_lease"]["value"],
       "age of the example buyer when that lease runs out", RAW)
record("bedok_in_budget_lease_gap", LEASE_NEEDED - NUMBERS["bedok_in_budget_typical_lease"]["value"], "years short of the lease needed", RAW)
record("buyer_shortlists", short_t.round(4).to_dict("records"), "table", "data/processed/buyer_shortlists.csv")

# ----------------------------------------------------------------------------
# 10. Claims the slide titles make: stop if any is false
# ----------------------------------------------------------------------------
_v = {k: d["value"] for k, d in NUMBERS.items()}
for t in ("bedok", "ang_mo_kio"):                      # slide 4
    assert 45 <= _v[f"{t}_within_pct_now"] <= 55, "'about half of sales fit the budget'"
    assert _v[f"{t}_fits_now"] == 0, "'none of those had the lease'"
assert _v["buyer_A"]["shortlist"] == ["WOODLANDS", "CHOA CHU KANG"], "slide 5: the two leaders, tied"
assert _v["gap_woodlands_sembawang"][0] > 0 and _v["gap_choa_chu_kang_sembawang"][0] > 0, "slide 5: clear of 3rd"
assert _v["fits_change_hi"] < 0, "2017 slide: the share fell"
# 2017 slide, fairer version: must always sit beside the S$600,000 comparison
assert round(_v["fits_pct_2017"]) == 79 and round(_v["fits_pct_now"]) == 20, "2017 slide: 79% to 20%"
assert round(_v["typical_budget_fits_pct_2017"]) == 46 and round(_v["typical_budget_fits_pct_now"]) == 28
assert _v["typical_budget_change_hi"] < 0, "2017 slide: the fall is real, not chance"
assert abs(_v["typical_budget_within_pct_now"] - _v["typical_budget_within_pct_2017"]) < 2, "like with like"
assert _v["typical_price_now"] > _v["typical_price_2017"], "'while prices rose'"
assert rank_t.loc["CHOA CHU KANG", "hi_block"] < 0, "slide 6: cheap for the same flat"
for t in ("BEDOK", "ANG MO KIO"):                      # slide 6: raw discount disappears
    assert rank_t.loc[t, "raw_vs_average_pct"] < 0 < rank_t.loc[t, "lo_block"]
    assert rank_t.loc[t, "typical_lease"] < rank_t["typical_lease"].median()
assert round(_v["distance_pct_per_km"]) == -3 and _v["distance_slope_range"][1] < 0, "slide 7"

assert all(49 <= _v[f"typical_budget_within_pct_{p}"] <= 52 for p in (NOW, THEN)), "2017 slide: 'about half in both periods'"
assert _v["low_price_long_lease_hi_now"] < _v["low_price_long_lease_lo_2017"], "2017 slide: the lease fall is real, not chance"
assert abs(_v["high_price_long_lease_pct_now"] - _v["high_price_long_lease_pct_2017"]) < 2, "report: hardly changed above the typical price"
assert set(_v["buyer_A"]["shortlist"]) < {x["town"] for x in _v["budget_alone_A"]["towns"]}, "slide 8: five towns become two of the five"
_b = sens.query("period == 'now' and budget == 500000 and lease_needed == 55").iloc[0]
assert _b["over_budget"] > 5 * _b["short_lease"], "slide 8: for the S$500,000 buyer, budget is the main limit"

# ----------------------------------------------------------------------------
# 11. Cross-check against the independent figures in the brief
# ----------------------------------------------------------------------------
cell = lambda t: tuple(int(x) for x in (now_t.loc[t, "sales"], now_t.loc[t, "sales"] - now_t.loc[t, "over_budget"],
                                        now_t.loc[t, "fits"]))
at = lambda p, b: float(sens.query("period == @p and budget == @b and lease_needed == 65")["fits_pct"].iloc[0])
v = {k: d["value"] for k, d in NUMBERS.items()}
CHECKS = [
    ("4-room sales, past 12 months / 2017", (11239, 8604), (v["sales_now"], v["sales_2017"])),
    ("Within S$600k, % now / 2017", (41.0, 89.7), (round(v["within_pct_now"], 1), round(v["within_pct_2017"], 1))),
    ("Within S$600k and 65+ years, % now / 2017", (20.5, 79.4), (round(v["fits_pct_now"], 1), round(v["fits_pct_2017"], 1))),
    ("Same, now, at S$500k / S$700k / S$800k", (1.5, 41.9, 52.2), tuple(round(at(NOW, b), 1) for b in (500_000, 700_000, 800_000))),
    ("Bedok: sales, in budget, also 65+", (556, 282, 0), cell("BEDOK")),
    ("Ang Mo Kio", (300, 141, 0), cell("ANG MO KIO")),
    ("Woodlands", (889, 711, 590), cell("WOODLANDS")),
    ("Choa Chu Kang", (510, 409, 329), cell("CHOA CHU KANG")),
]
# Aman's second set of expected figures: what budget alone would say, and the lease behind the 2017 change
alone = lambda b: [(x["town"], round(x["within_pct"], 1)) for x in v[f"budget_alone_{b}"]["towns"]]
long_ = lambda side: tuple(round(v[f"{side}_price_long_lease_pct_{p}"], 1) for p in (THEN, NOW))
CHECKS += [
    ("S$600k, budget alone: too close to call", [("JURONG WEST", 80.7), ("CHOA CHU KANG", 80.2), ("WOODLANDS", 80.0), ("YISHUN", 78.1), ("JURONG EAST", 71.5)], alone("A")),
    ("S$600k with 65 years", ["WOODLANDS", "CHOA CHU KANG"], v["buyer_A"]["shortlist"]),
    ("S$500k, budget alone: too close to call", [("JURONG WEST", 27.7), ("JURONG EAST", 25.0), ("YISHUN", 24.9)], alone("B")),
    ("S$500k with 55 years, then close behind", (["JURONG WEST", "YISHUN"], ["JURONG EAST"]),
     (v["buyer_B"]["shortlist"], [x["town"] for x in v["buyer_close_behind"] if x["buyer"] == "B"])),
    ("S$800k: towns with 95%+ in budget; with 70 years", (12, 2), (v["budget_alone_C"]["count"], len(v["buyer_C"]["shortlist"]))),
    ("At or below the typical price, 65+ years left, 2017 / now", (91.8, 54.4), long_("low")),
    ("Above the typical price, 65+ years left, 2017 / now", (87.0, 86.4), long_("high")),
]

(PROCESSED / "key_numbers.json").write_text(json.dumps(NUMBERS, indent=2, default=str) + "\n")
lines = [f"| `{k}` | {str(d['value'])[:160]} | {d['unit']} | `{d['source']}` | {d['code']} |" for k, d in NUMBERS.items()]
(PROCESSED / "key_numbers_table.md").write_text(
    "# Key numbers\n\nWritten by analysis.py. Do not edit by hand.\n\n"
    "| Name | Value | Unit | Source file | Code |\n|---|---|---|---|---|\n" + "\n".join(lines) + "\n")

# ----------------------------------------------------------------------------
# 12. Print
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    pd.set_option("display.width", 230, "display.max_columns", 40, "display.max_rows", 200)
    print("CROSS-CHECK")
    for name, want, got in CHECKS:
        print(f"  {'PASS' if want == got else 'FAIL'}  {name}: expected {want}, got {got}")
    assert all(want == got for _, want, got in CHECKS), "a figure differs from the brief: stop and explain, do not adjust"
    print("\nSENSITIVITY\n", sens.round(1).to_string(index=False))
    print("\nTOWNS, WORKED EXAMPLE, NOW\n", tables[NOW].drop(columns=["period", "shown"]).round(1).to_string(index=False))
    print("\nTOWNS, 2017\n", tables[THEN][["town", "sales", "fits", "short_lease", "over_budget", "fits_pct"]].round(1).to_string(index=False))
    print("\nSAME FLAT\n", rank_t.round(1).to_string())
    print("\nCOEFFICIENTS\n", pd.DataFrame(COEF).round(2).to_string(index=False))
    print("\nROBUST", rob)
    print("\nDISTANCE\n", dist_t.sort_values("km").round(1).to_string())
    print("\nBUYERS\n", short_t.round(1).to_string(index=False))
    print("\nKEY NUMBERS")
    for k, d in NUMBERS.items():
        if k not in ("sensitivity", "buyer_shortlists", "coefficient_table"):
            print(f"  {k} = {d['value']}  [{d['unit']}]")
