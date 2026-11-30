"""Fetchers and parsers for each primary data source.

Every fetch_* function returns a tidy DataFrame with columns ``date`` and ``value``
(plus extra columns where noted). Parsers are separated from the HTTP calls so
they can be unit-tested against saved responses.
"""
from __future__ import annotations

import io
import time
from datetime import date

import pandas as pd
import requests

USER_AGENT = "japan-econ-dashboard/1.0 (Kellogg coursework; contact via GitHub repo)"
TIMEOUT = 60
SAMPLE_START = "2004-01"  # one extra year so year-on-year rates start in Jan 2005


def _get(url: str, params: dict | None = None, retries: int = 3) -> requests.Response:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            r = requests.get(
                url,
                params=params,
                timeout=TIMEOUT,
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"},
            )
            r.raise_for_status()
            return r
        except requests.RequestException as exc:  # pragma: no cover - network
            last_exc = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET failed after {retries} attempts: {url} ({last_exc})")


# ---------------------------------------------------------------------------
# OECD Data Explorer (SDMX REST API, SDMX-JSON 1.0 "jsondata")
# ---------------------------------------------------------------------------
OECD_BASE = "https://sdmx.oecd.org/public/rest/data"

OECD_SERIES = {
    # Quarterly national accounts: real GDP, chain-linked volume, s.a.,
    # period-on-period (G1) and year-on-year (GY) growth. Compiled from
    # Cabinet Office (ESRI) Quarterly Estimates of GDP.
    "gdp": (
        "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,",
        "Q..JPN.S1..B1GQ......G1+GY.",
    ),
    # CPI all items, national methodology, index 2015=100, not s.a.
    # Compiled from Statistics Bureau of Japan (MIC).
    "cpi": (
        "OECD.SDD.TPS,DSD_PRICES_COICOP2018@DF_PRICES_C2018_ALL,",
        "JPN.M.N.CPI.IX._T.N._Z",
    ),
    # Monthly unemployment rate, 15+, s.a. From MIC Labour Force Survey.
    "unemployment": (
        "OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,",
        "JPN.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M",
    ),
    # Industrial production volume, industry excl. construction, s.a.,
    # index 2015=100. From METI Indices of Industrial Production.
    "industrial_production": (
        "OECD.SDD.STES,DSD_STES@DF_INDSERV,",
        "JPN.M.PRVM.IX.BTE.Y._Z._Z.N",
    ),
}


def oecd_url(dataflow: str, key: str) -> str:
    return f"{OECD_BASE}/{dataflow}/{key}"


def parse_oecd_jsondata(payload: dict) -> pd.DataFrame:
    """Parse an SDMX-JSON response requested with dimensionAtObservation=AllDimensions.

    Returns one row per observation with a column per dimension id, plus
    ``period`` (the TIME_PERIOD id) and ``value``. Time-period values in the
    response are NOT sorted, so we map by index rather than assuming order.
    """
    data = payload["data"]
    dims = data["structure"]["dimensions"]["observation"]
    obs = data["dataSets"][0].get("observations", {})
    rows = []
    for key, vals in obs.items():
        idx = [int(i) for i in key.split(":")]
        row = {}
        for d, i in zip(dims, idx):
            row[d["id"]] = d["values"][i]["id"]
        row["value"] = vals[0]
        rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.rename(columns={"TIME_PERIOD": "period"})
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df


def _period_to_date(p: pd.Series) -> pd.Series:
    """'2026-09' -> 2026-09-01; '2026-Q3' -> 2026-07-01 (start of period)."""
    s = p.astype(str)
    if s.str.contains("-Q").any():
        return pd.PeriodIndex(s.str.replace("-Q", "Q", regex=False), freq="Q").to_timestamp(how="start")
    return pd.to_datetime(s, format="%Y-%m")


def _fetch_oecd(name: str, start: str = SAMPLE_START) -> pd.DataFrame:
    dataflow, key = OECD_SERIES[name]
    r = _get(
        oecd_url(dataflow, key),
        params={
            "startPeriod": start if name != "gdp" else start[:4] + "-Q1",
            "dimensionAtObservation": "AllDimensions",
            "format": "jsondata",
        },
    )
    df = parse_oecd_jsondata(r.json())
    if df.empty:
        raise RuntimeError(f"OECD returned no observations for {name}")
    df["date"] = _period_to_date(df["period"])
    return df


def fetch_gdp() -> pd.DataFrame:
    """Columns: date, qoq (% q/q), qoq_saar (% q/q annualised), yoy (% y/y)."""
    df = _fetch_oecd("gdp")
    wide = df.pivot_table(index="date", columns="TRANSFORMATION", values="value").sort_index()
    out = pd.DataFrame(index=wide.index)
    out["qoq"] = wide.get("G1")
    out["qoq_saar"] = ((1 + out["qoq"] / 100) ** 4 - 1) * 100
    out["yoy"] = wide.get("GY")
    out = out.reset_index().dropna(subset=["qoq"])
    out["value"] = out["qoq_saar"]
    return out


def fetch_cpi() -> pd.DataFrame:
    """Columns: date, index (2015=100), value (= % y/y computed here)."""
    df = _fetch_oecd("cpi")[["date", "value"]].sort_values("date")
    df = df.rename(columns={"value": "index"})
    df["value"] = (df["index"] / df["index"].shift(12) - 1) * 100
    return df.dropna(subset=["value"]).reset_index(drop=True)


def fetch_unemployment() -> pd.DataFrame:
    df = _fetch_oecd("unemployment")[["date", "value"]]
    return df.sort_values("date").reset_index(drop=True)


def fetch_industrial_production() -> pd.DataFrame:
    """Columns: date, value (index 2015=100, s.a.), yoy (% y/y), ma3 (3-month avg)."""
    df = _fetch_oecd("industrial_production")[["date", "value"]].sort_values("date")
    df["yoy"] = (df["value"] / df["value"].shift(12) - 1) * 100
    df["ma3"] = df["value"].rolling(3).mean()
    return df[df["date"] >= "2005-01-01"].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Bank of Japan Time-Series Data Search API (launched Feb 2026, no key needed)
# ---------------------------------------------------------------------------
BOJ_BASE = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
BOJ_CREDIT = (
    'This service uses the API provided by the "Bank of Japan Time-Series Data Search." '
    "The Bank of Japan does not guarantee the content of the service."
)


def parse_boj_json(payload: dict) -> tuple[pd.DataFrame, dict]:
    if payload.get("STATUS") != 200:
        raise RuntimeError(f"BoJ API error {payload.get('MESSAGEID')}: {payload.get('MESSAGE')}")
    res = payload["RESULTSET"][0]
    dates = res["VALUES"]["SURVEY_DATES"]
    vals = res["VALUES"]["VALUES"]
    df = pd.DataFrame({"date": pd.to_datetime([str(d) for d in dates], format="%Y%m%d"), "value": vals})
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    meta = {k: res.get(k) for k in ("SERIES_CODE", "NAME_OF_TIME_SERIES", "UNIT", "FREQUENCY", "LAST_UPDATE")}
    return df.dropna(subset=["value"]).reset_index(drop=True), meta


def _fetch_boj(db: str, code: str, start: str = "200501") -> tuple[pd.DataFrame, dict]:
    frames, meta, pos = [], {}, None
    while True:
        params = {"format": "json", "lang": "en", "db": db, "code": code, "startDate": start}
        if pos:
            params["startPosition"] = pos
        payload = _get(BOJ_BASE, params=params).json()
        df, meta = parse_boj_json(payload)
        frames.append(df)
        pos = payload.get("NEXTPOSITION")
        if not pos:
            break
        time.sleep(1)  # be polite: BoJ asks users to space out repeated requests
    return pd.concat(frames, ignore_index=True).drop_duplicates("date"), meta


def fetch_call_rate() -> tuple[pd.DataFrame, dict]:
    """Uncollateralized overnight call rate, daily average (% p.a.)."""
    return _fetch_boj("FM01", "STRDCLUCON")


def fetch_usdjpy() -> tuple[pd.DataFrame, dict]:
    """USD/JPY spot rate at 17:00 JST, Tokyo market (yen per U.S. dollar)."""
    return _fetch_boj("FM08", "FXERD04")


# ---------------------------------------------------------------------------
# Ministry of Finance Japan: JGB benchmark yields (constant maturity)
# ---------------------------------------------------------------------------
MOF_HIST = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv"
MOF_CURR = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"


def parse_mof_csv(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), skiprows=1, na_values=["-"], dtype=str)
    df = df[["Date", "10Y"]].rename(columns={"Date": "date", "10Y": "value"})
    df["date"] = pd.to_datetime(df["date"], format="%Y/%m/%d", errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df.dropna().reset_index(drop=True)


def fetch_jgb10() -> pd.DataFrame:
    hist = parse_mof_csv(_get(MOF_HIST).content.decode("utf-8", errors="replace"))
    curr = parse_mof_csv(_get(MOF_CURR).content.decode("utf-8", errors="replace"))
    df = pd.concat([hist, curr]).drop_duplicates("date", keep="last").sort_values("date")
    return df[df["date"] >= "2005-01-01"].reset_index(drop=True)


# ---------------------------------------------------------------------------
# U.S. Treasury: Daily Treasury Par Yield Curve Rates
# ---------------------------------------------------------------------------
UST_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all"
)


def parse_treasury_csv(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text))
    df = df[["Date", "10 Yr"]].rename(columns={"Date": "date", "10 Yr": "value"})
    df["date"] = pd.to_datetime(df["date"], format="%m/%d/%Y")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df.dropna()


def fetch_ust10(start_year: int = 2005) -> pd.DataFrame:
    frames = []
    for year in range(start_year, date.today().year + 1):
        r = _get(
            UST_URL.format(year=year),
            params={"type": "daily_treasury_yield_curve", "field_tdr_date_value": year, "page": "", "_format": "csv"},
        )
        frames.append(parse_treasury_csv(r.text))
    return pd.concat(frames).drop_duplicates("date").sort_values("date").reset_index(drop=True)


def build_differential(ust: pd.DataFrame, jgb: pd.DataFrame) -> pd.DataFrame:
    """UST10 - JGB10 in percentage points, on dates both markets report."""
    m = ust.rename(columns={"value": "ust10"}).merge(jgb.rename(columns={"value": "jgb10"}), on="date", how="inner")
    m["value"] = m["ust10"] - m["jgb10"]
    return m.sort_values("date").reset_index(drop=True)


# ---------------------------------------------------------------------------
# BoJ policy-rate guideline (step series from BoJ Statements on Monetary Policy)
# ---------------------------------------------------------------------------
def build_policy_target(decisions: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """Expand the decisions table into a daily step series ending at ``end``."""
    d = decisions.copy()
    d["effective"] = pd.to_datetime(d["effective"])
    d = d.sort_values("effective")
    idx = pd.date_range(d["effective"].min(), end, freq="D")
    # Index-based forward fill: a blank target (no interest-rate target, e.g.
    # 2013-16 monetary-base targeting) stays blank until the next decision.
    s = d.set_index("effective")["target_plot"].reindex(idx, method="ffill")
    out = s.rename("value").reset_index().rename(columns={"index": "date"})
    return out
