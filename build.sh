#!/bin/sh
# Rebuild everything from the raw files. Run from anywhere:  sh build.sh
# Needs: the Python venv, Quarto, and Google Chrome (to print the two PDFs).
set -e
cd "$(dirname "$0")"
. "${VENV:-$HOME/projects/.venv}/bin/activate"

if [ "$1" != "pages" ]; then      # "sh build.sh pages" skips the data steps
  python data_check.py            # is the raw file what we expect?
  python analysis.py              # every number
  python check_tie_rule.py        # is the dashboard's tie rule cautious enough?
  python make_dashboard_data.py   # the dashboard's data file
fi
python build_design.py            # CSS, slide theme, chart style and fonts, from tokens.json
python charts.py                  # every chart
quarto render                     # the four pages

quarto run print_pdfs.js          # slides.pdf and report.pdf, printed with headless Chrome
quarto run print_pdfs.js shot figures/dashboard.png 1440 981 "dashboard.html"    # the README's picture

quarto run check_dashboard.js     # the dashboard's sums, against key_numbers.json
python check_numbers.py           # every figure, notice and PDF, across all four pieces
