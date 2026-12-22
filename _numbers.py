"""Numbers and small tables for the landing page, slides and report. Every figure comes from here.

Source: data/processed/key_numbers.json (written by analysis.py; each entry there names its
source file and code line). This file only formats; it calculates nothing new.
The asserts guard the wording: if the data stops supporting a sentence, rendering stops.
"""
import json
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from pathlib import Path

_PATH = Path(__file__).resolve().parent / "data" / "processed" / "key_numbers.json"
V = {k: d["value"] for k, d in json.loads(_PATH.read_text()).items()}
BUDGET, AGE, LEASE = V["example_budget"], V["example_age"], V["example_lease_needed"]


def town(t):
    return t.title()


def towns(names):
    names = [town(t) for t in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def fmt(x, dp=0):
    """Round halves up, as the dashboard does, so 88.5 years reads 89 in every piece."""
    return f"{Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-dp), ROUND_HALF_UP):,}"


def money(x):
    return "S$" + fmt(V[x] if isinstance(x, str) else x)


def about(x):                                  # a price people can say out loud: nearest S$1,000
    return money(Decimal(repr(float(x))).quantize(Decimal("1E3"), ROUND_HALF_UP))


def n(key):                                    # whole number, thousands separated
    return fmt(V[key])


def pc(key, dp=0):                             # a percentage, sign dropped: the sentence gives it
    return fmt(abs(V[key]), dp) + "%"


def rng(key, dp=0):                            # "19% to 22%", the 95% range beside a share
    lo, hi = (V[key.replace("_pct", f"_{e}")] for e in ("lo", "hi"))
    return f"{fmt(lo, dp)}% to {fmt(hi, dp)}%"


def alone(b):
    """What the buyer sees on budget alone. Twelve towns at S$800,000 are a count, not a tie."""
    x = V[f"budget_alone_{b}"]
    return f'{x["count"]} towns ' + ("had 95%+ in budget" if b == "C" else "too close to call")


def buyers(slide=False):
    """Three illustrative buyers. The slide keeps the price only; the report adds counts, size and lease."""
    out = []
    for b in "ABC":
        who, close = V[f"buyer_{b}"], [x for x in V["buyer_close_behind"] if x["buyer"] == b]
        out.append(f'<div class="buyer{" ours" if b == "A" else ""}"><p class="who">{money(who["budget"])}, age {who["age"]}</p>'
                   f'<p class="quiet">On budget alone:<br>{alone(b)}</p><p class="then">With {who["lease_needed"]} years of lease left:</p>')
        for r in (x for x in V["buyer_shortlists"] if x["buyer"] == b):
            out.append(f'<p class="town"><span>{town(r["town"])}</span><span>{fmt(r["fits_pct"])}%</span></p><p class="quiet">' +
                       (f'typically {about(r["fit_price"])}</p>' if slide else
                        f'{r["fits"]:,} of {r["sales"]:,} sales. Typically {money(r["fit_price"])}, {fmt(r["fit_area"])} sqm, {fmt(r["fit_lease"])} years left</p>'))
        for x in close:
            out.append(f'<p class="close-behind">Close behind: {town(x["town"])}, {fmt(x["fits_pct"])}%' + ("" if slide else f' of {x["sales"]:,} sales') + "</p>")
        if b == "B":
            out.append('<p class="limit">Budget is this buyer\'s main limit</p>')
        out.append("" if slide else f'<p class="go"><a href="dashboard.html?budget={who["budget"]}&amp;type=4-room&amp;age={who["age"]}">Open in the dashboard</a></p>')
        out.append("</div>")
    return '<div class="buyers">' + "".join(out) + "</div>"


def sensitivity(period="now"):
    """Share that fits at every budget and lease need."""
    S = {(r["budget"], r["lease_needed"]): r for r in V["sensitivity"] if r["period"] == period}
    budgets, leases = sorted({k[0] for k in S}), sorted({k[1] for k in S})
    head = "".join(f"<th>{l} years</th>" for l in leases)
    body = "".join(f"<tr><th>{money(b)}</th>" + "".join(
        f'<td{" class=\"example\"" if (b, l) == (BUDGET, LEASE) else ""}>{fmt(S[b, l]["fits_pct"], 1)}%</td>' for l in leases) + "</tr>" for b in budgets)
    return f'<table class="grid"><thead><tr><th>Budget</th>{head}</tr></thead><tbody>{body}</tbody></table>'


def coefficients():
    rows = [r for r in V["coefficient_table"] if r["term"][0].isupper() is False or r["term"].split()[0] in ("2", "3", "5", "Executive")]
    rows = [r for r in rows if not r["term"].startswith("1 room")]
    say = lambda x: f"{'+' if x > 0 else '−'}{fmt(abs(x), 1)}%"
    body = "".join(f'<tr><th>{escape(r["term"].replace(" room", "-room"))}</th><td>{say(r["effect_pct"])}</td>'
                   f'<td>{say(r["lo_block"])} to {say(r["hi_block"])}</td><td>{say(r["lo_hc3"])} to {say(r["hi_hc3"])}</td></tr>' for r in rows)
    return ('<table class="grid"><thead><tr><th>Difference in the flat</th><th>Price per sqm</th><th>95% range, by block</th>'
            f'<th>95% range, HC3</th></tr></thead><tbody>{body}</tbody></table>')


def figure(file, sub, alt, kind="wide", source="Source: HDB resale flat prices, data.gov.sg. Past 12 months: Dec 2025 to Nov 2026. Not adjusted for inflation."):
    """One chart: what is measured, the chart (redrawn for phones) and its source. The section title states the finding."""
    text = f'<figure class="{kind}"><figcaption>{escape(sub)}</figcaption><picture>'
    text += f'<source media="screen and (max-width: 720px)" srcset="figures/phone/{file}"><img src="figures/report/{file}" alt="{escape(alt)}"></picture>'
    return text + (f'<p class="source">{escape(source)}</p>' if source else "") + "</figure>"


# ---- the wording every piece relies on ---------------------------------------------------------
NAMED = ["CHOA CHU KANG", "BEDOK", "ANG MO KIO"]                           # the three towns in the same-flat title
A, B, C = (V[f"buyer_{b}"]["shortlist"] for b in "ABC")
assert A == ["WOODLANDS", "CHOA CHU KANG"] and len({tuple(A), tuple(B), tuple(C)}) == 3
assert round(V["within_pct_now"]) == 41 and round(V["fits_pct_now"]) == 20
assert (V["within_pct_2017"] - V["within_pct_now"]) > 2 * (V["lease_ok_any_price_pct_2017"] - V["lease_ok_any_price_pct_now"])   # "mostly price"
assert 45 <= V["short_of_within_pct_now"] <= 55                        # "half of the sales in budget"
assert V["budget_alone_A"]["count"] == 5 and V["budget_alone_B"]["count"] == 3 and V["budget_alone_C"]["count"] == 12
assert V["budget_alone_B"]["all_over_pct"] > 90                         # "budget is this buyer's main limit"
_c = next(r for r in V["sensitivity"] if (r["period"], r["budget"], r["lease_needed"]) == ("now", 800000, 70))
assert _c["short_lease"] > _c["over_budget"]                            # "more sales miss on lease than on price"
KM = [r["km"] for r in V["buyer_shortlists"]]                           # how far out the six shortlisted towns are
assert V["cheap_for_distance"] == ["BUKIT PANJANG", "SENGKANG"]
assert V["jurong_east_same_flat_rank"] - V["jurong_east_raw_rank"] >= 5   # "Jurong East looks cheaper than it is"
