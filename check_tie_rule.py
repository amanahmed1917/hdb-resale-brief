"""
Marks the dashboard's "too close to call" rule against the real whole-block test.

Run from the project folder:    python check_tie_rule.py
Writes: data/processed/dashboard_tie_rule.csv

The page ships no block data, so it cannot run the block test itself. It uses a cautious
formula instead. Two towns are "too close to call" when the gap in their shares is under
    1.96 x sqrt(D x (pa(1-pa)/(na+4) + pb(1-pb)/(nb+4))),   p = (fits+2)/(n+4)
D (the design factor) allows for sales in one block being alike. This script tries several D.
"""
import itertools
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
raw = pd.read_csv(next((ROOT / "data" / "raw").glob("*.csv")), dtype=str, keep_default_na=False)
raw = raw[raw["month"].between("2025-12", "2026-11") | (raw["month"].str[:4] == "2017")]
lease = raw["remaining_lease"].str.extract(r"^(\d+) years?(?: (\d+) months?)?$").fillna("0").astype(int)
raw["lease_m"] = lease[0] * 12 + lease[1]
raw["price"] = raw["resale_price"].astype(float)
raw["period"] = np.where(raw["month"].str[:4] == "2017", "2017", "now")
SETTINGS = list(itertools.product((400_000, 500_000, 600_000, 700_000, 800_000, 1_000_000), (40, 55, 65, 74)))
DRAWS, MIN_SALES, TOP = 1000, 20, 5

cases = []
for (_, ftype), sub in raw.groupby(["period", "flat_type"]):
    res = {}
    for i, (town, d) in enumerate(sub.groupby("town")):
        if len(d) < MIN_SALES:
            continue
        price, months = d["price"].to_numpy()[:, None], d["lease_m"].to_numpy()[:, None]
        fits = (price <= [b for b, _ in SETTINGS]) & (months >= [y * 12 for _, y in SETTINGS])
        inv = pd.factorize(d["block"] + "|" + d["street_name"])[0]
        totals = np.zeros((inv.max() + 1, len(SETTINGS) + 1))
        np.add.at(totals, inv, np.column_stack([np.ones(len(d)), fits]))
        n_blocks = len(totals)
        w = np.random.default_rng(900 + i).multinomial(n_blocks, np.full(n_blocks, 1 / n_blocks), size=DRAWS)
        sums = w @ totals
        res[town] = (len(d), fits.sum(axis=0), sums[:, 1:] / sums[:, :1])
    for k in range(len(SETTINGS)):
        order = sorted(res, key=lambda t: -res[t][1][k] / res[t][0])[:TOP]
        for a, b in itertools.combinations(order, 2):
            (na, fa, ba), (nb, fb, bb) = res[a], res[b]
            if fa[k] == 0:
                continue
            pa, pb = (fa[k] + 2) / (na + 4), (fb[k] + 2) / (nb + 4)
            cases.append((fa[k] / na - fb[k] / nb, pa * (1 - pa) / (na + 4) + pb * (1 - pb) / (nb + 4),
                          np.percentile(ba[:, k] - bb[:, k], 2.5) > 0))
cases = np.array(cases, dtype=float)
truth = cases[:, 2] == 1
out = []
for D in (1, 2, 2.5, 3, 4, 5):
    clear = cases[:, 0] > 1.96 * np.sqrt(D * cases[:, 1])
    out.append({"design_factor": D, "pairs": len(cases), "agree_pct": (clear == truth).mean() * 100,
                "wrongly_clear_pct": (clear & ~truth).sum() / clear.sum() * 100,
                "missed_pct": (~clear & truth).sum() / truth.sum() * 100})
out = pd.DataFrame(out).round(2)
out.to_csv(ROOT / "data" / "processed" / "dashboard_tie_rule.csv", index=False)
print(out.to_string(index=False))
