# Data sources

## HDB resale flat prices

| Item | Value |
|---|---|
| Dataset | Resale flat prices based on registration date from Jan-2017 onwards |
| Publisher | Housing & Development Board (HDB), via data.gov.sg |
| Dataset ID | `d_8b84c4ee58e3cfc0ece0d773c8ca6abc` |
| URL | https://data.gov.sg/datasets/d_8b84c4ee58e3cfc0ece0d773c8ca6abc/view |
| Access date | 22 December 2026 |
| First month in file | January 2017 |
| Latest month in file | December 2026 (part month: the file was downloaded before the month ended) |
| Rows | 247,382 |
| SHA-256 of the file used | `a7eeababd6f2b34c7c0254fbdca5dfdf9408c7b2d3087f6b571e9b8e0aab6799` |

Counts, months and checksum are produced by `data_check.py` and saved in
`data/processed/data_check.json`. The dataset is updated daily, so a later download will
differ.

## URA planning area boundaries (for the approximate town map)

| Item | Value |
|---|---|
| Dataset | Master Plan 2025 Planning Area Boundary (No Sea) |
| Publisher | Urban Redevelopment Authority (URA), via data.gov.sg |
| Dataset ID | `d_2cc750190544007400b2cfd5d7f53209` |
| URL | https://data.gov.sg/datasets/d_2cc750190544007400b2cfd5d7f53209/view |
| Format and size on the page | GeoJSON, 2.1 MB (page read on 23 December 2026) |
| Last updated, per the page | 29 December 2025 |
| Access date | 23 December 2026 |
| Planning areas in file | 55 |
| SHA-256 of the file used | `e6ecc1743de5c39ec154a30b3b8037896fbc6c5f863e10c7dbfd77de12706c9c` |

URA calls the boundaries indicative and says they may not coincide with existing
developments in some areas. HDB towns are not the same as URA planning areas, so any map
made from this file is approximate. The matching used is in
`data/processed/town_area_match.csv`.

## The age-95 lease rule (CPF and HDB)

All pages read on 23 December 2026. Paraphrased:

- **CPF:** if the lease does not cover the youngest buyer to age 95, the CPF savings that can
  be used may be pro-rated. A property generally needs at least 20 years of lease left before
  CPF can be used.
  https://www.cpf.gov.sg/member/infohub/educational-resources/how-much-cpf-oa-can-you-use-for-your-next-home
- **HDB loan:** the loan limit is up to 75%, and is pro-rated down from that when the lease
  does not cover the youngest applicant to age 95. The lease must be more than 20 years.
  https://www.hdb.gov.sg/buying-a-flat/flat-grant-and-loan-eligibility/housing-loan/housing-loan-from-hdb
- **Start date:** the age-95 test applies from 10 May 2019.
  https://www.cpf.gov.sg/member/infohub/news/cpf-related-announcements/more-flexibility-to-buy-a-home-for-life-while-safeguarding-retir

## Raffles Place reference point

Raffles Place MRT station, 1.28389 N, 103.85139 E, from Wikipedia (read on 23 December 2026):
https://en.wikipedia.org/wiki/Raffles_Place_MRT_station. `analysis.py` checks that it falls
inside URA's Downtown Core planning area. Used for straight-line distance only.

## Licence and acknowledgement

Licence: Singapore Open Data Licence, version 1.0
(https://data.gov.sg/open-data-licence, read on 22 December 2026).

The licence requires a conspicuous notice that acknowledges the source and links to the
licence. This is the licence's example notice with its placeholders filled in; use it in
this file, the site footer and the data slide:

> Contains information from Resale flat prices based on registration date from Jan-2017
> onwards accessed on 22 December 2026 from data.gov.sg which is made available under the
> terms of the Singapore Open Data Licence version 1.0
> https://data.gov.sg/open-data-licence

The same notice for the map file:

> Contains information from Master Plan 2025 Planning Area Boundary (No Sea) accessed on
> 23 December 2026 from data.gov.sg which is made available under the terms of the Singapore
> Open Data Licence version 1.0 https://data.gov.sg/open-data-licence

The licence also says the data must not be used in a way that suggests official status or
endorsement by any agency. This is an independent personal project and is not affiliated
with or endorsed by HDB, URA, CPF Board or the Singapore Government.

## What the publisher says about the data

Paraphrased from the notes on the dataset page (read on 22 December 2026):

- Floor area is approximate. It includes purchased recess areas, space added under
  upgrading programmes, roof terraces and similar.
- Resale transactions that may not reflect the full market price are excluded, such as
  sales between relatives and sales of part shares.
- Resale prices are indicative only, because the agreed price depends on many factors.

## Fonts

Inter and Source Serif 4, from https://github.com/google/fonts (downloaded 23 December 2026),
both under the SIL Open Font License 1.1. Originals and licences are in `design/fonts/`;
`build_design.py` cuts smaller copies from them.

## Handling

- The raw file in `data/raw/` is never edited.
- Processed and dashboard files carry no block or street name.
