# Evidence of verification

## Part A – Data checks: one observation per series vs. the original source

These checks were performed on **2026-11-30** (03:25–03:30 UTC). Each value was pulled from the exact API or file that `pipeline/sources.py` calls, then compared with the original publisher's own release.

| # | Series | Observation | Value the dashboard's source returns | Original publisher's figure | Match? |
|---|--------|-------------|---------------------------------------|-----------------------------|--------|
| 1 | Real GDP growth | 2026 Q3 | OECD QNA q/q = −0.0238% → annualised **−0.10%** | Cabinet Office, 1st preliminary QE (16 Nov 2026): real GDP −0.0% q/q, **−0.1% annualised** | ✅ |
| 1b | Real GDP growth | 2026 Q2 | OECD q/q = 0.4332% → annualised **1.74%** | Cabinet Office revised Q2 to **1.7%** annualised (16 Nov 2026 release) | ✅ |
| 2 | CPI inflation | Sep 2026 | OECD all-items CPI, y/y = **2.1%** (Oct 2026 = 2.3%) | Statistics Bureau of Japan (MIC), 23 Oct 2026: all items **up 2.1%** y/y | ✅ |
| 3 | Unemployment | Sep 2026 | OECD = **2.4%** (s.a.) | MIC Labour Force Survey, 30 Oct 2026: **2.4%**, down 0.1 pt | ✅ |
| 4 | Industrial production | Sep 2026 | OECD index 94.558 vs Aug 92.736 → **+1.96% m/m** | METI revised report (16 Nov 2026): **+2.0% m/m** (OECD rebases METI's 2020=100 index to 2015=100, so we compare growth, not levels) | ✅ |
| 5 | BoJ call rate | 26 Nov 2026 | BoJ API FM01 STRDCLUCON = **1.227%** | BoJ guideline since 18 Sep 2026: call rate "around **1.25%**". Data step from 0.977% to 1.227% on 24 Sep 2026, the effective date in the BoJ's 18 Sep statement | ✅ |
| 6a | JGB 10y | 26 Nov 2026 | MOF jgbcme.csv, 10Y = **2.704%** | Same MOF file (the MOF is the original publisher) | ✅ |
| 6b | UST 10y | 25 Nov 2026 | Treasury par yield CSV, 10 Yr = **4.85%** (27 Nov = 4.94%) | Same Treasury file (Treasury is the original publisher) | ✅ |
| 6 | Differential | 25 Nov 2026 | 4.85 − JGB 10y (25 Nov) | computed | (check in app's Data tab) |
| 7 | USD/JPY | 26 Nov 2026 | BoJ API FM08 FXERD04 = **¥159.17 per $** | BoJ Time-Series Data Search, "US.Dollar/Yen Spot Rate at 17:00 in JST" (BoJ is the original publisher) | ✅ |

Notes
* The MIC rebased the CPI to 2025=100 in August 2026. The retroactive revision moved the June 2026 y/y by −0.1 pt. The OECD series reflects the official y/y rates, as the Sep/Oct match shows.
* Rows 5–7 come straight from the original publishers (BoJ, MOF, Treasury). For these the check confirms that our parser reads the right column and date.

### How to repeat a check yourself
* BoJ: `https://www.stat-search.boj.or.jp/api/v1/getDataCode?format=json&lang=en&db=FM08&code=FXERD04&startDate=202611`
* MOF: `https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv`
* Treasury: `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv`
* OECD unemployment: `https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,/JPN.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M?startPeriod=2026-08&format=jsondata&dimensionAtObservation=AllDimensions`

## Part B – Successful refresh

TODO after first run (screenshot evidence):
1. Screenshot of the dashboard header showing **"Last successful data refresh: …"** next to a chart caption showing **"Latest observation: …"** (two different timestamps).
2. Screenshot of the GitHub **Actions** tab showing a green "Refresh Japan dashboard data" run, or the terminal output of `python refresh.py`. Expected format:

```
[ok]   gdp                    rows=    87 latest=2026-07-01 (new data)
[ok]   cpi                    rows=   262 latest=2026-10-01 (new data)
...
Refresh finished: 8 ok, 0 failed. Last successful refresh: 2026-11-30T...
```
3. Run it a second time and show the log reporting `no new observations`. That shows a successful refresh even when the sources have released nothing new.
4. Optionally paste the last rows of `data/refresh_log.csv` here.
