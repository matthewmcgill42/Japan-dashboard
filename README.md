# Japan Economy Monitor

A Streamlit dashboard that tracks seven indicators of Japan's economy from **primary sources**. It refreshes itself on a schedule.

**Guiding question:** Is Japan's economy strong enough, with inflation sustainably near 2%, for the Bank of Japan to keep normalising policy? And how is that showing up in US–Japan rate differentials and the yen?

| # | Indicator | Units | Freq. | Source (original publisher → access route) | Transformation |
|---|-----------|-------|-------|---------------------------------------------|----------------|
| 1 | Real GDP growth | % | Q | Cabinet Office (ESRI) → OECD QNA API | q/q % annualised here: ((1+g)^4−1)×100; OECD y/y also shown |
| 2 | CPI inflation | % y/y | M | Statistics Bureau of Japan (MIC) → OECD Prices API | y/y computed here from the index (2015=100) |
| 3 | Unemployment rate | % of labour force, s.a. | M | MIC Labour Force Survey → OECD Labour API | none |
| 4 | Industrial production | Index 2015=100, s.a. | M | METI IIP → OECD STES API | 3-month moving average added |
| 5 | BoJ policy rate | % p.a. | D | Bank of Japan Time-Series Data Search API (FM01 `STRDCLUCON`) + target from BoJ statements | none |
| 6 | US–Japan 10y differential | percentage points | D | U.S. Treasury par yield curve (10 Yr) & MOF Japan JGB benchmark yields (10Y) | UST10 − JGB10, matched on date |
| 7 | USD/JPY | **yen per U.S. dollar** (higher = weaker yen) | D | BoJ API (FM08 `FXERD04`, 17:00 JST Tokyo spot) | none |

**Sample:** January 2005 to the latest release. That covers the 2006–07 hikes, the GFC, Abenomics/QQE (2013), negative rates (2016), the 2022–24 yen slide and the 2024–26 hiking cycle. A sidebar slider sets the chart start year (default 2012).

## Run it locally (Mac)

```bash
cd japan-econ-dashboard
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python refresh.py          # first download (~1 min); prints one line per series
streamlit run app.py       # opens http://localhost:8501
```

## Automatic refresh

The refresh happens in three ways, all writing the same `data/` files:

1. **Scheduled (primary):** `.github/workflows/refresh.yml` runs `refresh.py` at 01:30 and 13:30 UTC every day on GitHub Actions. It commits the new CSVs and keeps the console output as a downloadable artifact. The **Actions** tab shows every run (timestamped evidence).
2. **On load:** if the snapshot is more than 12 hours old, the app re-downloads before drawing.
3. **On demand:** the **Refresh data now** button in the sidebar, or **Run workflow** in GitHub Actions.

The dashboard shows the **last successful refresh time** (Chicago & UTC) at the top. Each chart shows its **latest observation date** separately. `data/refresh_log.csv` records every attempt, one row per series: status, latest observation, and whether new data arrived. A source that fails keeps its previous values and is flagged.

### Deploy to Streamlit Community Cloud (free)

1. Push this folder to a new GitHub repo.
2. Go to share.streamlit.io → **Create app** → choose the repo, branch `main`, file `app.py`.
3. Every scheduled data commit from GitHub Actions triggers a redeploy automatically.

## Tests

`python -m pytest -q` runs parser tests built from real responses captured on 2026-11-30.

## Notes & limitations

* The four macro series come from the OECD's API, which republishes the Japanese agencies' releases. They usually appear there days to a few weeks after the national release. The values match the national releases (see `docs/VERIFICATION.md`).
* The BoJ policy-rate *target* line comes from `data/boj_policy_decisions.csv`. That file has to be updated by hand after each Monetary Policy Meeting. The *actual* call rate updates automatically, and the app warns if the two diverge by more than 15 bp.
* BoJ API credit (required by the BoJ's terms): *This service uses the API provided by the "Bank of Japan Time-Series Data Search." The Bank of Japan does not guarantee the content of the service.* If you publish the app, the BoJ also asks you to email post.rsd17@boj.or.jp with the subject "[Release of the service using the API]".
