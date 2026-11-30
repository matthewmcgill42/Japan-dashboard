# Prompt used to produce the dashboard

Tool: Claude (Anthropic), working as an AI coding agent. It researched the data endpoints, wrote the code and tests, and checked the data against the sources.

## 1. Original prompt (as submitted)

> I want to build a Streamlit dashboard focused on Japan's economy. I'd like to track seven indicators:
> * Real GDP growth
> * CPI inflation
> * Unemployment rate
> * Industrial production
> * Bank of Japan policy rate
> * US–Japan 10-year government bond yield differential
> * USD/JPY exchange rate (yen per dollar)
>
> Let me know if you would recommend any other indicators instead. Here is the assignment for reference: *[assignment text: choose a country; 4–8 indicators from reliable primary sources; report units, frequency, source and latest observation date per chart; state FX quotation conventions and transformations; choose a sample period with enough context; refresh on a schedule; show last successful refresh separately from latest observation date; check one observation per series against its source; demonstrate a successful refresh; submit dashboard, prompt and verification evidence.]*

## 2. Consolidated specification (reusable version of the prompt)

> Build a Streamlit dashboard monitoring Japan's economy around one question: *is growth and inflation strong enough for the Bank of Japan to keep normalising policy, and how does that show up in rate differentials and the yen?*
>
> **Data (primary sources only, no API keys):**
> - Real GDP (Cabinet Office), CPI (Statistics Bureau/MIC), unemployment (MIC Labour Force Survey) and industrial production (METI). Access them through the OECD SDMX API, which republishes the national releases in a stable machine-readable form.
> - BoJ call rate and USD/JPY from the Bank of Japan's Time-Series Data Search API (FM01 `STRDCLUCON`, FM08 `FXERD04`).
> - 10-year JGB yield from the Ministry of Finance CSV; 10-year UST yield from the U.S. Treasury daily par yield curve CSV.
> - The BoJ policy-rate guideline as a step series from a small decisions table citing BoJ statements, with a warning if the actual call rate drifts more than 15 bp from it.
>
> **Presentation:** one chart per indicator, starting January 2005 (with a start-year slider). Under every chart, state the units, frequency, source, latest observation date and any transformation. Compute GDP q/q annualised and CPI y/y from the index. Say explicitly that USD/JPY is yen per dollar and that higher means a weaker yen. Use one y-axis per chart and a restrained colour palette. Add a KPI strip and a data tab with downloadable CSVs.
>
> **Automation:** a `refresh.py` that downloads every series and writes CSVs plus `metadata.json` (last successful refresh, latest observation per series). It appends a row per series to `refresh_log.csv`. A failed source must keep its old data. Schedule it twice daily with GitHub Actions, which commits the data and uploads the log. The app also refreshes itself when its data is over 12 hours old and has a manual refresh button. Show the last successful refresh time separately from latest observation dates.
>
> **Quality:** write unit tests for every parser using real captured responses. Verify one observation per series against the original publisher and document it in `docs/VERIFICATION.md`.

## 3. Follow-up decisions made with the agent
* Use OECD as the access route for the four national-statistics series. The Japanese agencies publish in file formats whose URLs change every release, or need a registered API key (e-Stat). The verification table confirms that the OECD values match the national releases.
* Use the 17:00 JST Tokyo spot rate (BoJ) for USD/JPY, which keeps the FX series from a Japanese primary source.
* Plot the policy-rate target with gaps during the QE (2001–06) and QQE (2013–16) periods, when the BoJ had no interest-rate target. Plot the 0–0.1% ranges at their midpoint.
