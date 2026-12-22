# Can you afford a flat that lasts?

**[Open the live dashboard](https://amanahmed1917.github.io/hdb-resale-brief/dashboard.html)** or [see the full site](https://amanahmed1917.github.io/hdb-resale-brief/).

**S$600,000 covers 41% of recent 4-room HDB resale sales. Ask for a lease that lasts until a 30-year-old turns 95, and only 20% are left.**

A cheap flat is often cheap because its lease is short. If the lease will not last until the youngest buyer is 95, the CPF savings and HDB loan they can use may be reduced. So this project asks which towns sell flats that fit a budget *and* have enough lease left, and lets you check your own numbers.

![The dashboard: a budget and age go in; the share of sales that fit, a bar for each town and a map come out](figures/dashboard.png)

## What it found

For an example buyer aged 30 with S$600,000 for a 4-room flat, who needs 65 years of lease:

- **Budget alone gives the wrong shortlist.** Five towns are too close to call on price. Add the lease and two are left: Woodlands (66% of sales fit) and Choa Chu Kang (65%).
- **In Bedok and Ang Mo Kio, about half of sales were in budget, and none of those had the lease.**
- **It has got harder since 2017, even allowing for higher prices.** With the budget set at each period's typical price, the share that fits fell from 46% to 28%. With the same S$600,000 it fell from 79% to 20%, but that is the same dollar amount in both years, while prices rose.
- **The trade-off is distance.** The price of the same flat falls about 3% for each km from the centre.

These are shares of sales that happened from December 2025 to November 2026, not of flats for sale now. They are associations, not causes, and not financial advice.

## The four pieces

| Piece | What it is for |
|---|---|
| `index.qmd` | Landing page: the finding in one screen |
| `dashboard.qmd` | Your own budget, age and flat type, worked out in the browser from individual sales |
| `slides.qmd`, `slides.pdf` | The argument in ten slides |
| `report.qmd`, `report.pdf` | The full reasoning, with the method in an appendix |

## How it works

1. `data_check.py` checks the raw file: columns, months, duplicates, fingerprint.
2. `analysis.py` works out every number and writes it to `data/processed/key_numbers.json`, with its source and code line. It stops if a claim in a title is no longer true.
3. `charts.py` draws the charts, and stops if two labels overlap. Colours, fonts and sizes come from `design/tokens.json`.
4. `check_numbers.py` and `check_dashboard.js` compare every figure on every page with `key_numbers.json`.

Flats in the same block sell at similar prices, so the 95% ranges redraw whole blocks, not single sales. If a difference between two towns could be zero, the project calls it a tie.

## Rebuild it

You need Python 3.14, [Quarto](https://quarto.org) 1.11 and Google Chrome (it prints the PDFs).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
VENV=.venv sh build.sh
```

The site is written to `_site/`. To see it, run `quarto preview`. The dashboard needs a web server, so opening its file directly will not work.

## Limits

- Past sales, not listings. Nothing on commute, condition or amenities.
- Budget means the sale price only: no stamp duty, grants or renovation.
- Prices are not adjusted for inflation.
- The age-95 rule began in May 2019, so for 2017 it is a yardstick applied backwards.
- HDB towns and URA planning areas do not match exactly, so the map is approximate.

## Data and licence

Contains information from Resale flat prices based on registration date from Jan-2017 onwards accessed on 22 December 2026 from data.gov.sg which is made available under the terms of the Singapore Open Data Licence version 1.0 https://data.gov.sg/open-data-licence

Contains information from Master Plan 2025 Planning Area Boundary (No Sea) accessed on 23 December 2026 from data.gov.sg which is made available under the terms of the Singapore Open Data Licence version 1.0 https://data.gov.sg/open-data-licence

Dataset links, file fingerprints and the CPF and HDB pages behind the lease rule are in [`data/SOURCES.md`](data/SOURCES.md). Fonts: Inter and Source Serif 4, SIL Open Font License 1.1 (in `design/fonts`).

By Aman Ahmed. An independent personal project, not affiliated with or endorsed by HDB, URA, CPF Board or the Singapore Government.
