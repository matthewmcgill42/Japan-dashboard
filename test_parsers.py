"""Parser tests built from real responses captured on 2026-11-30 (trimmed)."""
import pandas as pd
import pytest

from pipeline import sources as src


def _sdmx(dims, time_ids, obs):
    """Minimal SDMX-JSON 1.0 body in the shape the OECD API returns."""
    observation = [{"id": d, "values": [{"id": v} for v in vals]} for d, vals in dims]
    observation.append({"id": "TIME_PERIOD", "values": [{"id": t} for t in time_ids]})
    return {"data": {"dataSets": [{"observations": obs}],
                     "structure": {"dimensions": {"observation": observation}}}}


def test_oecd_unsorted_time_mapping():
    # Real IP response: time values come back unsorted (Sep, Jun, Aug, Jul)
    body = _sdmx([("REF_AREA", ["JPN"])], ["2026-09", "2026-06", "2026-08", "2026-07"],
                 {"0:0": [94.55783, 0], "0:1": [94.74003, 0], "0:2": [92.73591, 0], "0:3": [95.3777, 0]})
    df = src.parse_oecd_jsondata(body)
    df["date"] = src._period_to_date(df["period"])
    got = df.set_index("period")["value"].to_dict()
    assert got["2026-09"] == pytest.approx(94.55783)
    assert got["2026-07"] == pytest.approx(95.3777)
    assert df.loc[df.period == "2026-09", "date"].iloc[0] == pd.Timestamp("2026-09-01")


def test_oecd_quarterly_dates_and_multiple_series():
    body = _sdmx([("REF_AREA", ["JPN"]), ("TRANSFORMATION", ["G1", "GY"])],
                 ["2026-Q3", "2026-Q1", "2026-Q2"],
                 {"0:0:0": [-0.023832603], "0:0:1": [0.471245794], "0:0:2": [0.433223833],
                  "0:1:0": [1.1]})
    df = src.parse_oecd_jsondata(body)
    df["date"] = src._period_to_date(df["period"])
    q3 = df[(df.period == "2026-Q3") & (df.TRANSFORMATION == "G1")]
    assert q3["date"].iloc[0] == pd.Timestamp("2026-07-01")
    assert q3["value"].iloc[0] == pytest.approx(-0.023832603)
    assert len(df[df.TRANSFORMATION == "GY"]) == 1


def test_boj_parser_drops_nulls():
    body = {"STATUS": 200, "MESSAGEID": "M181000I", "NEXTPOSITION": None, "RESULTSET": [{
        "SERIES_CODE": "FXERD04", "NAME_OF_TIME_SERIES": "US.Dollar/Yen Spot Rate at 17:00 in JST, Tokyo Market",
        "UNIT": "Yen per U.S. Dollar", "FREQUENCY": "DAILY", "LAST_UPDATE": 20261130,
        "VALUES": {"SURVEY_DATES": [20261124, 20261125, 20261126, 20261127],
                   "VALUES": [159.35, 159.22, 159.17, None]}}]}
    df, meta = src.parse_boj_json(body)
    assert len(df) == 3
    assert df.iloc[-1]["date"] == pd.Timestamp("2026-11-26")
    assert df.iloc[-1]["value"] == pytest.approx(159.17)
    assert meta["UNIT"] == "Yen per U.S. Dollar"


def test_boj_parser_raises_on_error():
    with pytest.raises(RuntimeError):
        src.parse_boj_json({"STATUS": 400, "MESSAGEID": "M181013E", "MESSAGE": "nonexistent series code"})


MOF_SAMPLE = """Interest Rate (November 2026),,,,,,,,,,,,,,,(Unit : %)
Date,1Y,2Y,3Y,4Y,5Y,6Y,7Y,8Y,9Y,10Y,15Y,20Y,25Y,30Y,40Y
2026/11/2,1.671,1.88,1.982,2.136,2.243,2.326,2.429,2.569,2.692,2.817,3.362,3.669,3.972,3.94,3.96
2026/11/26,1.606,1.747,1.826,1.968,2.073,2.159,2.271,2.413,2.561,2.704,3.294,3.615,3.947,3.956,4.049
,,,,,,,,,,,,,,,
"  If you cannot download the latest csv data, please clear the browser's cache and download again.",,,,,,,,,,,,,,
"""

MOF_HIST_SAMPLE = """Interest Rate,,,,,,,,,,,,,,,(Unit : %)
Date,1Y,2Y,3Y,4Y,5Y,6Y,7Y,8Y,9Y,10Y,15Y,20Y,25Y,30Y,40Y
1974/9/24,10.327,9.362,8.83,8.515,8.348,8.29,8.24,8.121,8.127,-,-,-,-,-,-
"""


def test_mof_parser():
    df = src.parse_mof_csv(MOF_SAMPLE)
    assert list(df["value"]) == [2.817, 2.704]
    assert df.iloc[-1]["date"] == pd.Timestamp("2026-11-26")
    assert src.parse_mof_csv(MOF_HIST_SAMPLE).empty  # '-' treated as missing


UST_SAMPLE = '''Date,"1 Mo","1.5 Month","2 Mo","3 Mo","4 Mo","6 Mo","1 Yr","2 Yr","3 Yr","5 Yr","7 Yr","10 Yr","20 Yr","30 Yr"
11/27/2026,4.27,4.28,4.30,4.35,4.38,4.46,4.61,4.69,4.72,4.74,4.82,4.94,5.36,5.33
11/25/2026,4.27,4.27,4.30,4.34,4.37,4.44,4.56,4.61,4.64,4.65,4.74,4.85,5.28,5.24
'''


def test_treasury_parser_and_differential():
    ust = src.parse_treasury_csv(UST_SAMPLE)
    assert ust.set_index("date").loc["2026-11-27", "value"] == pytest.approx(4.94)
    jgb = pd.DataFrame({"date": pd.to_datetime(["2026-11-25", "2026-11-26"]), "value": [2.70, 2.704]})
    diff = src.build_differential(ust, jgb)
    # only 11/25 is in both markets' calendars
    assert len(diff) == 1
    assert diff.iloc[0]["value"] == pytest.approx(4.85 - 2.70)


def test_policy_target_keeps_gaps():
    decisions = pd.DataFrame({
        "effective": ["2010-10-05", "2013-04-04", "2016-02-16"],
        "target_plot": [0.05, None, -0.10]})
    s = src.build_policy_target(decisions, pd.Timestamp("2016-03-01")).set_index("date")["value"]
    assert s.loc["2012-01-01"] == pytest.approx(0.05)
    assert pd.isna(s.loc["2014-06-01"])  # no rate target during monetary-base targeting
    assert s.loc["2016-03-01"] == pytest.approx(-0.10)


def test_cpi_yoy_transform(monkeypatch):
    idx = pd.date_range("2024-01-01", periods=13, freq="MS")
    fake = pd.DataFrame({"date": idx, "value": [100.0] * 12 + [103.0], "period": ""})
    monkeypatch.setattr(src, "_fetch_oecd", lambda name: fake)
    out = src.fetch_cpi()
    assert len(out) == 1
    assert out.iloc[0]["value"] == pytest.approx(3.0)


def test_gdp_annualisation(monkeypatch):
    fake = pd.DataFrame({"date": pd.to_datetime(["2026-04-01", "2026-04-01"]),
                         "TRANSFORMATION": ["G1", "GY"], "value": [0.433223833, 1.2], "period": ""})
    monkeypatch.setattr(src, "_fetch_oecd", lambda name: fake)
    out = src.fetch_gdp()
    assert out.iloc[0]["qoq_saar"] == pytest.approx(((1.00433223833) ** 4 - 1) * 100)
    assert out.iloc[0]["yoy"] == pytest.approx(1.2)
