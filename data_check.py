"""Stage 1 data check. Reads the raw HDB CSV, changes nothing in it, and reports.

Source of every number printed here: the single CSV in data/raw/
(data.gov.sg dataset d_8b84c4ee58e3cfc0ece0d773c8ca6abc).

Run from the project folder:  python data_check.py
"""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "processed" / "data_check.json"

EXPECTED_COLUMNS = [
    "month", "town", "flat_type", "block", "street_name", "storey_range",
    "floor_area_sqm", "flat_model", "lease_commence_date", "remaining_lease",
    "resale_price",
]

# --- load -------------------------------------------------------------------
files = sorted((ROOT / "data" / "raw").glob("*.csv"))
assert len(files) == 1, f"expected exactly one CSV in data/raw, found {len(files)}"
raw_path = files[0]
sha_before = hashlib.sha256(raw_path.read_bytes()).hexdigest()

# Read everything as text so that nothing is silently converted or dropped.
df = pd.read_csv(raw_path, dtype=str, keep_default_na=False)
assert list(df.columns) == EXPECTED_COLUMNS, f"columns changed: {list(df.columns)}"


def section(title):
    print(f"\n=== {title} ===")


section("shape and months")
assert df["month"].str.fullmatch(r"\d{4}-\d{2}").all(), "unexpected month format"
months = sorted(df["month"].unique())
expected_months = pd.period_range(months[0], months[-1], freq="M").astype(str)
missing_months = sorted(set(expected_months) - set(months))
print(f"rows {len(df):,} | columns {df.shape[1]} | {months[0]} to {months[-1]} "
      f"| {len(months)} months | missing months: {missing_months or 'none'}")
print("rows in the last 6 months:")
print(df["month"].value_counts().sort_index().tail(6).to_string())

section("nulls, blanks and stray spaces")
blank = {c: int((df[c].str.strip() == "").sum()) for c in df.columns}
padded = {c: int((df[c] != df[c].str.strip()).sum()) for c in df.columns}
nullish = {c: int(df[c].str.strip().str.lower().isin(["na", "n/a", "nan", "null", "-"]).sum())
           for c in df.columns}
print(f"blank cells: {sum(blank.values())} | 'NA'-style text: {sum(nullish.values())} "
      f"| cells with leading/trailing spaces: {sum(padded.values())}")

section("duplicates")
full_dupe_extra = int(df.duplicated().sum())            # copies beyond the first
full_dupe_rows = int(df.duplicated(keep=False).sum())   # every row in a repeated group
print(f"rows identical in all 11 columns: {full_dupe_extra} extra copies "
      f"({full_dupe_rows} rows involved, {full_dupe_extra / len(df):.2%} of rows)")

section("categories")
towns = sorted(df["town"].unique())
print(f"{len(towns)} towns: {', '.join(towns)}")
type_counts = df["flat_type"].value_counts()
print("flat types:")
print(pd.DataFrame({"rows": type_counts, "share": (type_counts / len(df)).map("{:.1%}".format)})
      .to_string())
first_month = df.groupby("town")["month"].min()
late_towns = first_month[first_month > f"{months[0][:4]}-12"]
print(f"towns with no sales in {months[0][:4]}: {late_towns.to_dict() or 'none'}")

# --- type conversion --------------------------------------------------------
section("floor_area_sqm and resale_price conversion")
area = pd.to_numeric(df["floor_area_sqm"], errors="coerce")
price = pd.to_numeric(df["resale_price"], errors="coerce")
year = df["month"].str[:4].astype(int)
print(f"unparsed floor areas: {int(area.isna().sum())} | unparsed prices: {int(price.isna().sum())}")
assert area.notna().all() and price.notna().all()
assert (area > 0).all() and (price > 0).all(), "non-positive area or price"
psm = price / area                      # S$ per sqm, per transaction
work = df.assign(area=area, price=price, psm=psm, year=year)

print("floor area (sqm) by flat type:")
print(work.groupby("flat_type")["area"].describe()[["count", "min", "50%", "max"]].to_string())
print("price (S$) by flat type:")
print(work.groupby("flat_type")["price"].describe()[["min", "50%", "max"]]
      .map("{:,.0f}".format).to_string())
print("price per sqm (S$) by flat type:")
print(work.groupby("flat_type")["psm"].describe()[["min", "50%", "max"]]
      .map("{:,.0f}".format).to_string())

# Outlier screen (assumption): a value is "unusual" if its log is more than
# 1.5 x the interquartile range outside the quartiles of its flat type.
def outside_fences(s):
    logs = np.log(s)
    q1, q3 = logs.quantile([0.25, 0.75])
    return (logs < q1 - 1.5 * (q3 - q1)) | (logs > q3 + 1.5 * (q3 - q1))


odd_area = work.groupby("flat_type")["area"].transform(outside_fences).astype(bool)
# Price per sqm is screened within flat type AND year, because prices rose over time.
odd_psm = work.groupby(["flat_type", "year"])["psm"].transform(outside_fences).astype(bool)
print(f"\nunusual floor area: {int(odd_area.sum()):,} rows ({odd_area.mean():.2%}) "
      f"| unusual price per sqm: {int(odd_psm.sum()):,} rows ({odd_psm.mean():.2%})")

show = ["month", "town", "flat_type", "flat_model", "area", "price", "psm"]  # no block/street
for label, frame in [("5 largest floor areas", work.nlargest(5, "area")),
                     ("5 smallest floor areas", work.nsmallest(5, "area")),
                     ("5 highest price per sqm", work.nlargest(5, "psm")),
                     ("5 lowest price per sqm", work.nsmallest(5, "psm"))]:
    print(f"\n{label}:")
    print(frame[show].to_string(index=False, formatters={"psm": "{:,.0f}".format}))
print("\nwhere the unusual price-per-sqm rows are (top 5 towns):")
print(work.loc[odd_psm, "town"].value_counts().head(5).to_string())

# --- remaining lease --------------------------------------------------------
section("remaining_lease parsing")
shapes = df["remaining_lease"].str.replace(r"\d+", "N", regex=True).value_counts()
print("text patterns (digits shown as N):")
print(shapes.to_string())
parts = df["remaining_lease"].str.extract(r"^(?P<y>\d+) years?(?: (?P<m>\d+) months?)?$")
unparsed = int(parts["y"].isna().sum())
lease_months = parts["m"].fillna("0").astype(int)
lease_years = parts["y"].astype(float) + lease_months / 12
print(f"unparsed: {unparsed} | months part range: {lease_months.min()}-{lease_months.max()} "
      f"| remaining lease: {lease_years.min():.2f} to {lease_years.max():.2f} years")
assert unparsed == 0 and lease_months.max() <= 11

# Cross-check against lease_commence_date (HDB leases run for 99 years).
commence = df["lease_commence_date"].astype(int)
sale_year = year + (df["month"].str[5:].astype(int) - 1) / 12
implied = 99 - (sale_year - commence)
gap = lease_years - implied
print(f"lease start years: {commence.min()} to {commence.max()}")
print("parsed lease minus (99 - years since lease start), in years:")
print(gap.describe()[["min", "50%", "max"]].round(2).to_string())
print(f"rows where the two disagree by more than 1.5 years: {int((gap.abs() > 1.5).sum())}")

section("storey_range")
storeys = sorted(df["storey_range"].unique())
assert df["storey_range"].str.fullmatch(r"\d{2} TO \d{2}").all()
low = pd.Series(storeys).str[:2].astype(int)
high = pd.Series(storeys).str[-2:].astype(int)
print(f"{len(storeys)} bands, {storeys[0]} ... {storeys[-1]}; widths {sorted(set(high - low + 1))}; "
      f"overlapping: {bool((low.values[1:] <= high.values[:-1]).any())}")

# --- the one kind of inconsistency worth listing ----------------------------
section("rows where remaining lease disagrees with the lease start year")
odd_lease = work.assign(commence=commence, remaining=df["remaining_lease"])[gap.abs() > 1.5]
print(odd_lease[["month", "town", "flat_type", "area", "price", "commence", "remaining"]]
      .to_string(index=False))

# --- how many sales does a cell need? (supports proposal (c)) ----------------
section("sales per cell")
work["quarter"] = pd.PeriodIndex(df["month"], freq="M").asfreq("Q").astype(str)
annual4 = (work[work["flat_type"] == "4 ROOM"].groupby(["town", "year"]).size()
           .unstack(fill_value=0))
quarterly = (work.groupby(["town", "flat_type", "quarter"]).size())
full_grid = len(towns) * work["flat_type"].nunique() * work["quarter"].nunique()
cell_tests = {}
for n_min in (10, 20, 30):
    low_annual = annual4 < n_min
    ok = quarterly >= n_min
    cell_tests[n_min] = {
        "annual_4room_cells_below": int(low_annual.values.sum()),
        "annual_4room_cells_total": int(low_annual.size),
        "annual_4room_towns_affected": sorted(annual4.index[low_annual.any(axis=1)]),
        "quarterly_cells_shown": int(ok.sum()),
        "quarterly_cells_with_any_sale": int(quarterly.size),
        "quarterly_grid_size": int(full_grid),
        "share_of_sales_in_shown_quarterly_cells": round(float(quarterly[ok].sum() / len(work)), 4),
    }
    t = cell_tests[n_min]
    print(f"minimum {n_min}: annual 4 ROOM cells below = {t['annual_4room_cells_below']} of "
          f"{t['annual_4room_cells_total']} ({', '.join(t['annual_4room_towns_affected']) or 'none'})"
          f"\n            quarterly town x type cells shown = {t['quarterly_cells_shown']:,} of "
          f"{t['quarterly_cells_with_any_sale']:,} with any sale, holding "
          f"{t['share_of_sales_in_shown_quarterly_cells']:.1%} of sales")

# Sampling noise of a median: resample n sales from large cells (4 ROOM, 200+ sales
# in a town-year) and see how far the median moves. Fixed seed so it reruns identically.
rng = np.random.default_rng(0)
big_cells = [g["psm"].to_numpy() for _, g in
             work[work["flat_type"] == "4 ROOM"].groupby(["town", "year"]) if len(g) >= 200]
noise = {}
for n in (5, 10, 20, 30, 50):
    half_widths = []
    for values in big_cells:
        medians = np.median(rng.choice(values, size=(2000, n), replace=True), axis=1)
        lo, hi = np.percentile(medians, [2.5, 97.5])
        half_widths.append((hi - lo) / 2 / np.median(values))
    noise[n] = round(float(np.median(half_widths)), 4)
print(f"\ntypical 95% sampling error of a median price per sqm ({len(big_cells)} large cells):")
for n, hw in noise.items():
    print(f"  n = {n:>2}: about +/- {hw:.1%}")

# The estimate above draws sales one at a time. Sales in one block are alike, so redo it
# drawing whole blocks until there are n sales. This is the more honest figure.
noise_block = {}
for n in (10, 20, 30):
    half_widths = []
    for _, g in work[work["flat_type"] == "4 ROOM"].groupby(["town", "year"]):
        if len(g) < 200:
            continue
        blocks = [b.to_numpy() for _, b in g.groupby(["block", "street_name"])["psm"]]
        medians = [np.median(np.concatenate([blocks[j] for j in rng.integers(0, len(blocks), n)])[:n])
                   for _ in range(1000)]
        lo, hi = np.percentile(medians, [2.5, 97.5])
        half_widths.append((hi - lo) / 2 / np.median(g["psm"]))
    noise_block[n] = round(float(np.median(half_widths)), 4)
    print(f"  drawing whole blocks, n = {n}: about +/- {noise_block[n]:.1%}")

# --- save and confirm the raw file is untouched ------------------------------
sha_after = hashlib.sha256(raw_path.read_bytes()).hexdigest()
assert sha_after == sha_before, "raw file changed while being read"

summary = {
    "raw_file": raw_path.name,
    "raw_sha256": sha_before,
    "rows": len(df),
    "first_month": months[0],
    "latest_month": months[-1],
    "missing_months": missing_months,
    "towns": len(towns),
    "flat_types": {k: int(v) for k, v in type_counts.items()},
    "blank_cells": sum(blank.values()),
    "exact_duplicate_extra_rows": full_dupe_extra,
    "unusual_floor_area_rows": int(odd_area.sum()),
    "unusual_price_per_sqm_rows": int(odd_psm.sum()),
    "remaining_lease_unparsed": unparsed,
    "remaining_lease_min_years": round(float(lease_years.min()), 2),
    "remaining_lease_max_years": round(float(lease_years.max()), 2),
    "remaining_lease_inconsistent_rows": int((gap.abs() > 1.5).sum()),
    "rows_by_month_latest_year": {k: int(v) for k, v in
                                  df.loc[year == year.max(), "month"].value_counts()
                                  .sort_index().items()},
    "min_sales_tests": cell_tests,
    "median_sampling_error_by_n": noise,
    "median_sampling_error_by_n_whole_blocks": noise_block,
}
OUT.write_text(json.dumps(summary, indent=2) + "\n")
print(f"\nraw file unchanged (sha256 {sha_before[:12]}...). summary written to "
      f"{OUT.relative_to(ROOT)}")
