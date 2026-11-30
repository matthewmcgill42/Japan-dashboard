"""Download every series from its primary source and write data/*.csv.

Run manually (`python refresh.py`) or on a schedule (GitHub Actions, cron).
Each run appends a row per series to data/refresh_log.csv, and writes
data/metadata.json with the last successful refresh time and the latest
observation date for every series. A series that fails keeps its previous
CSV, so one broken source never blanks the dashboard.
"""
from __future__ import annotations

import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from pipeline import sources as src

DATA = Path(__file__).parent / "data"
LOG = DATA / "refresh_log.csv"
META = DATA / "metadata.json"


def _jobs():
    def call_rate():
        df, meta = src.fetch_call_rate()
        return df, {"boj_last_update": meta.get("LAST_UPDATE")}

    def usdjpy():
        df, meta = src.fetch_usdjpy()
        return df, {"boj_last_update": meta.get("LAST_UPDATE")}

    def yields():
        ust = src.fetch_ust10()
        jgb = src.fetch_jgb10()
        return src.build_differential(ust, jgb), {}

    def policy_target():
        decisions = pd.read_csv(DATA / "boj_policy_decisions.csv")
        return src.build_policy_target(decisions, pd.Timestamp.today().normalize()), {}

    return {
        "gdp": lambda: (src.fetch_gdp(), {}),
        "cpi": lambda: (src.fetch_cpi(), {}),
        "unemployment": lambda: (src.fetch_unemployment(), {}),
        "industrial_production": lambda: (src.fetch_industrial_production(), {}),
        "call_rate": call_rate,
        "policy_target": policy_target,
        "yield_differential": yields,
        "usdjpy": usdjpy,
    }


def run(only: list[str] | None = None) -> dict:
    DATA.mkdir(exist_ok=True)
    started = datetime.now(timezone.utc)
    meta = json.loads(META.read_text()) if META.exists() else {"series": {}}
    log_rows = []
    for name, job in _jobs().items():
        if only and name not in only:
            continue
        t0 = datetime.now(timezone.utc)
        try:
            df, extra = job()
            if df.empty:
                raise RuntimeError("no rows returned")
            old_latest = meta["series"].get(name, {}).get("latest_observation")
            df.to_csv(DATA / f"{name}.csv", index=False, date_format="%Y-%m-%d")
            latest = df.dropna(subset=["value"])["date"].max()
            latest_s = pd.Timestamp(latest).strftime("%Y-%m-%d")
            meta["series"][name] = {
                "latest_observation": latest_s,
                "latest_value": float(df.loc[df["date"] == latest, "value"].iloc[-1]),
                "rows": int(len(df)),
                "last_success_utc": t0.isoformat(timespec="seconds"),
                **extra,
            }
            status, msg = "ok", ("new data" if latest_s != old_latest else "no new observations")
            print(f"[ok]   {name:22s} rows={len(df):6d} latest={latest_s} ({msg})")
        except Exception as exc:  # keep going; log the failure
            status, msg = "error", f"{type(exc).__name__}: {exc}"
            latest_s = meta["series"].get(name, {}).get("latest_observation", "")
            print(f"[FAIL] {name:22s} {msg}", file=sys.stderr)
            traceback.print_exc()
        log_rows.append(
            {"run_started_utc": started.isoformat(timespec="seconds"), "series": name,
             "status": status, "latest_observation": latest_s, "message": msg}
        )

    ok = [r for r in log_rows if r["status"] == "ok"]
    if ok:
        meta["last_successful_refresh_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta["last_attempt_utc"] = started.isoformat(timespec="seconds")
    meta["last_attempt_ok"] = len(ok) == len(log_rows)
    META.write_text(json.dumps(meta, indent=2))

    log_df = pd.DataFrame(log_rows)
    log_df.to_csv(LOG, mode="a", header=not LOG.exists(), index=False)
    return {"ok": len(ok), "failed": len(log_rows) - len(ok), "meta": meta}


if __name__ == "__main__":
    result = run(sys.argv[1:] or None)
    print(f"\nRefresh finished: {result['ok']} ok, {result['failed']} failed. "
          f"Last successful refresh: {result['meta'].get('last_successful_refresh_utc')}")
    sys.exit(1 if result["ok"] == 0 else 0)
