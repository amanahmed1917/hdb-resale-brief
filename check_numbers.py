"""Check all four pieces against data/processed/key_numbers.json.

Run after `sh build.sh pages` (build.sh runs it last):   python check_numbers.py

1. Source: figures typed by hand in the .qmd files are only the ones listed in TYPED, and each
   of those is tied to a key number, so a data change stops the check.
2. Pages: every number on the landing page, slides and report matches a key number.
3. Same story: the headline figures appear in every piece that should carry them.
4. The 79% to 20% comparison never appears without the fairer 46% to 28%.
5. Licence notices are complete wherever they are required.
6. PDFs: page counts, and no address or folder of this computer inside.
7. Privacy: no personal path, e-mail, block or street in anything that ships. Page weight.
"""
import html
import json
import re
import zlib
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "_site"
V = {k: d["value"] for k, d in json.loads((ROOT / "data/processed/key_numbers.json").read_text()).items()}


def fmt(x, dp=0):
    return f"{Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-dp), ROUND_HALF_UP):,}"


# Wording that contains digits but is not a result: names, dates, method terms
FIXED = [r"22 December 2026", r"23 December 2026", r"Jan-2017 onwards", r"Master Plan 2025", r"version 1\.[01]", r"May 2019",
         r"(?:December|November) 20\d\d", r"(?:Dec|Nov) 20\d\d", r"\b2017\b", r"\b[1-5]-room\b", r"\b95%", r"\bHC3\b", r"past 12 months", r"PDF pages? \d",
         r"1 to 2 minutes", r"\b[38] minutes", r"\b10 more years", r"\b3 floors", r"Source Serif 4", r"Python 3\.14", r"\b1\.11\b", r"\b[1-4]\. ",
         r"(?:last|lasts|must last|buyer is|yardstick|turns|is|to age|[Aa]ge)[ -]95\b", r"\b95 minus"]
# Results typed as words in titles and alt text, each tied to its key number
TYPED = {"600,000": V["example_budget"], "30": V["example_age"], "65": V["example_lease_needed"], "20.5": V["fits_pct_now"], "59.0": 100 - V["within_pct_now"],
         "26": V["towns_shown_now"], "66": V["woodlands_fits_pct_now"], "79": V["fits_pct_2017"], "20": V["fits_pct_now"], "46": V["typical_budget_fits_pct_2017"],
         "28": V["typical_budget_fits_pct_now"], "52": V["bedok_in_budget_typical_lease"], "82": V["bedok_in_budget_lease_ends_age"], "13": V["bedok_in_budget_lease_gap"],
         "23": abs(V["choa_chu_kang_vs_average_pct"]), "25": abs(V["choa_chu_kang_raw_vs_average_pct"]), "41": V["within_pct_now"], "11": abs(V["bedok_raw_vs_average_pct"]), "3": V["bedok_vs_average_pct"],
         "12": abs(V["ang_mo_kio_raw_vs_average_pct"]), "6": V["ang_mo_kio_vs_average_pct"]}
for text, value in TYPED.items():
    assert text == fmt(value, len(text.split(".")[1]) if "." in text else 0), f"typed figure {text} no longer matches {value}"
assert fmt(V["short_pct_now"], 1) == "20.5" and len(V["towns_none_fit_now"]) == 12 and fmt(V["choa_chu_kang_fits_pct_now"]) == "65"


def strip_fixed(text):
    for pattern in FIXED:
        text = re.sub(pattern, " ", text)
    return text


numbers = lambda text: [t.rstrip(",.") for t in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]

# --- 1. source
for name in ("index.qmd", "slides.qmd", "report.qmd"):
    text = (ROOT / name).read_text()
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)                       # front matter
    alts = " ".join(re.findall(r'(?:fig-)?alt="([^"]*)"', text) + re.findall(r'^  "([^"]*)"[,)]', text, flags=re.M))
    text = re.sub(r"```\{python\}.*?```", "", text, flags=re.S)
    text = re.sub(r"`\{python\}[^`]*`", "", text)
    text = re.sub(r"!\[\]\([^)]*\)(\{[^}]*\})?|<[^>]+>|\]\([^)]*\)", "", text)       # images, tags, link targets
    typed = [x for x in numbers(strip_fixed(text.replace("\\", "") + " " + alts)) if x not in TYPED]
    assert not typed, f"{name}: figures typed by hand: {typed}"
    print(f"{name}: no untracked hand-typed figures")

# --- 2. pages


def walk(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from walk(v)
    elif isinstance(value, (int, float)):
        yield abs(value)


allowed = {fmt(x, p) for k, v in V.items() if not k.startswith("whatif_") for x in walk(v) for p in (0, 1, 2)}
allowed |= {str(len(V["towns_none_fit_now"])), "95"}
allowed |= {fmt(Decimal(repr(float(r["fit_price"]))).quantize(Decimal("1E3"), ROUND_HALF_UP)) for r in V["buyer_shortlists"]}     # slide 8 rounds prices to S$1,000


def page_text(name):
    page = (SITE / name).read_text()
    page = page[page.index("<body"):]
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", page, flags=re.S)
    page = re.sub(r'<img\b[^>]*?\balt="([^"]*)"[^>]*>', r" \1 ", page)                # a chart's words are drawn as shapes, so read its description
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


TEXT = {n: page_text(n) for n in ("index.html", "slides.html", "report.html")}
TEXT["README.md"] = " ".join(re.sub(r"```.*?```|`[^`]*`|\]\([^)]*\)", " ", (ROOT / "README.md").read_text(), flags=re.S).split())
for name, text in TEXT.items():
    found = numbers(strip_fixed(text))
    unknown = sorted(set(found) - allowed)
    assert not unknown, f"{name}: numbers not in key_numbers.json: {unknown}"
    print(f"{name}: all {len(found)} figures found in key_numbers.json")

# --- 3 and 4. one story
P = lambda k: fmt(abs(V[k])) + "%"
for name, wanted in {"README.md": ["within_pct_now", "fits_pct_now", "woodlands_fits_pct_now", "distance_pct_per_km"], "index.html": ["within_pct_now", "fits_pct_now"], "slides.html": ["within_pct_now", "fits_pct_now", "fits_pct_2017", "distance_pct_per_km", "low_price_long_lease_pct_2017", "low_price_long_lease_pct_now"],
                     "report.html": ["within_pct_now", "fits_pct_now", "fits_pct_2017", "distance_pct_per_km", "low_price_long_lease_pct_2017", "low_price_long_lease_pct_now"]}.items():
    for k in wanted:
        assert P(k) in TEXT[name], f"{name}: {k} ({P(k)}) is missing"
titles = re.findall(r"^## (.*?)(?: \{.*\})?$", (ROOT / "slides.qmd").read_text(), flags=re.M)
report_titles = re.findall(r"^## (.*?)(?: \{\..*\})?$", (ROOT / "report.qmd").read_text(), flags=re.M)
assert len(titles) == 10 and titles[1:8] == report_titles[:-1] and report_titles[-1].startswith("Appendix"), "the report must follow the slides' order"
assert "in ten slides" in TEXT["index.html"], "the landing page must say how many slides there are"
for name, text in TEXT.items():
    if P("fits_pct_2017") in text:
        assert P("typical_budget_fits_pct_2017") in text and P("typical_budget_fits_pct_now") in text and "same dollar amount" in text, f"{name}: fairer comparison missing"
for name in ("slides.html", "report.html"):                        # budget alone: 5 and 3 towns are ties; the 12 are only a count
    for b, words in (("A", "too close to call"), ("B", "too close to call"), ("C", "had 95%+ in budget")):
        assert f'{V[f"budget_alone_{b}"]["count"]} towns {words}' in TEXT[name], f"{name}: budget alone, buyer {b}"
    assert re.search(r"White(?: areas)?(?: have|:)? no HDB town in this data, or too few sales", TEXT[name]), f"{name}: white areas on the map not explained"
logic = (ROOT / "dashboard_logic.js").read_text()
assert "same dollar amount" in logic and "typical price instead" in logic
print("same headline figures and order in every piece; the fairer comparison is always beside 79% to 20%")

# --- 5. licence
HDB = "Resale flat prices based on registration date from Jan-2017 onwards accessed on 22 December 2026"
URA = "Master Plan 2025 Planning Area Boundary (No Sea) accessed on 23 December 2026"
assert "White: no HDB town in this data" in (ROOT / "dashboard_view.js").read_text()
END = "from data.gov.sg which is made available under the terms of the Singapore Open Data Licence version 1.0 https://data.gov.sg/open-data-licence"
sources = " ".join(re.sub(r"^\s*>\s?", "", (ROOT / "data/SOURCES.md").read_text(), flags=re.M).split())
for name, text in {**TEXT, "dashboard.html": page_text("dashboard.html"), "data/SOURCES.md": sources}.items():
    assert HDB in text and URA in text and END in text, f"{name}: licence notice missing or changed"
drafts = [f for d in ("_archive", "_review", "data/raw") for f in (ROOT / "_site" / d).rglob("*") if f.is_file()]
assert not drafts, f"old drafts or raw files in the built website: {drafts[:3]}"
print("both licence notices are in SOURCES.md, README.md and on all four pages")

# --- 6. PDFs
for name, ok in (("slides.pdf", (10,)), ("report.pdf", (5, 6, 7))):
    raw = body = (ROOT / name).read_bytes()
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", raw, re.S):
        try:
            body += zlib.decompress(m.group(1))
        except zlib.error:
            pass
    pages = len(re.findall(rb"/Type\s*/Page(?![s\w])", body))
    assert pages in ok, f"{name}: {pages} pages"
    for bad in (b"/" + b"Users/", b"127.0.0" + b".1", b"local" + b"host"):
        assert bad not in body, f"{name}: contains {bad}"
    print(f"{name}: {pages} pages, {len(raw) / 1e6:.1f} MB, nothing from this computer inside")

# --- 7. privacy and weight
ships = [p for p in ROOT.rglob("*") if p.is_file() and p.suffix in {".py", ".js", ".css", ".scss", ".qmd", ".md", ".json", ".csv", ".html", ".yml", ".sh", ".svg", ".txt"}
         and not {"_archive", "_review", ".quarto", "raw", "site_libs", "__pycache__"} & set(p.relative_to(ROOT).parts)]
for p in ships:
    text = p.read_text()
    assert not re.search("/" + r"Users/\w", text), f"{p.name}: home-folder path"
    mail = [m for m in re.findall(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}", text)] if "OFL" not in p.name else []
    assert not mail, f"{p.name}: e-mail address"
for p in (ROOT / "data" / "processed").glob("*.csv"):
    head = p.read_text().split("\n")[0].lower()
    assert "street" not in head and not re.search(r"\bblock\b", head), f"{p.name}: block or street column"
data = json.loads((ROOT / "data/processed/dashboard_data.json").read_text())
assert set(data) == {"towns", "types", "min_sales", "sales", "trend", "map"}
page = (SITE / "dashboard.html").read_text()
local = {SITE / x for x in re.findall(r'(?:src|href)="([^"#?:]+)"', page) if (SITE / x).is_file() and not x.endswith((".pdf", ".html"))}
local |= {SITE / x for x in ("dashboard.html", "dashboard_view.js", "dashboard_logic.js", "data/processed/dashboard_data.json")}
weight = sum(p.stat().st_size for p in local) / 1e6
assert weight < 4, f"dashboard is {weight:.1f} MB"
print(f"{len(ships)} files scanned: no personal path, e-mail, block or street. Dashboard weighs {weight:.1f} MB (limit 4)")
