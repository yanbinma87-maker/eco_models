"""Download free, public macro-economic data.

Usable from the GUI (Settings > Download / refresh data) or from the command line:

    python -m world_macro.download --start 2000 --end 2024

Each source is written only after it downloaded successfully, so a failed
refresh never destroys data you already have.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

import requests

from . import config

ProgressFn = Callable[[float, str], None]

WB_BASE = "https://api.worldbank.org/v2"
COMTRADE_BASE = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
LAND_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/"
    "geojson/ne_110m_land.geojson"
)
USER_AGENT = "world-macro-viz/1.0 (python-requests)"


class Cancelled(Exception):
    pass


def _write_json_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def load_manifest() -> dict:
    if config.MANIFEST_FILE.exists():
        try:
            return json.loads(config.MANIFEST_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return {"sources": {}}


class Downloader:
    def __init__(
        self,
        start_year: int = config.DEFAULT_START_YEAR,
        end_year: int = config.DEFAULT_END_YEAR,
        progress: ProgressFn | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ):
        self.start = start_year
        self.end = end_year
        self.progress = progress or (lambda frac, msg: print(f"[{frac*100:5.1f}%] {msg}"))
        self.is_cancelled = is_cancelled or (lambda: False)
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.errors: list[str] = []

    # ------------------------------------------------------------------ utils
    def _check(self):
        if self.is_cancelled():
            raise Cancelled()

    def _get(self, url: str, params: dict | None = None, retries: int = 6) -> requests.Response:
        delay = 2.0
        for attempt in range(retries):
            self._check()
            try:
                r = self.session.get(url, params=params, timeout=60)
            except requests.RequestException as e:
                if attempt == retries - 1:
                    raise
                self.progress(-1, f"network error ({e.__class__.__name__}), retrying...")
            else:
                if r.status_code == 429 or r.status_code >= 500:
                    if attempt == retries - 1:
                        r.raise_for_status()
                else:
                    r.raise_for_status()
                    return r
            self._sleep(delay)
            delay = min(delay * 1.7, 20)
        raise RuntimeError("unreachable")

    def _sleep(self, seconds: float):
        end = time.time() + seconds
        while time.time() < end:
            self._check()
            time.sleep(0.1)

    # -------------------------------------------------------------- run all
    def run(self, sources: Iterable[str] = ("worldbank", "comtrade", "naturalearth")) -> dict:
        sources = list(sources)
        manifest = load_manifest()
        steps = {"worldbank": self.download_worldbank, "comtrade": self.download_comtrade,
                 "naturalearth": self.download_land}
        n = len(sources)
        for i, src in enumerate(sources):
            base, span = i / n, 1 / n
            sub = lambda frac, msg, b=base, s=span: self.progress(b + max(frac, 0) * s if frac >= 0 else -1, msg)
            try:
                info = steps[src](sub)
            except Cancelled:
                self.progress(-1, "Cancelled.")
                raise
            except Exception as e:  # keep going with other sources
                msg = f"{config.SOURCES[src]['name']}: {e}"
                self.errors.append(msg)
                self.progress(-1, f"FAILED - {msg}")
                continue
            entry = dict(config.SOURCES[src])
            entry.update(info)
            entry["retrieved"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            manifest["sources"][src] = entry
            _write_json_atomic(config.MANIFEST_FILE, manifest)
        self.progress(1.0, "Done." if not self.errors else f"Done with {len(self.errors)} error(s).")
        return manifest

    # ------------------------------------------------------------ World Bank
    def _wb_fetch(self, countries: str, indicator: str) -> list[dict]:
        url = f"{WB_BASE}/country/{countries}/indicator/{indicator}"
        params = {"format": "json", "date": f"{self.start}:{self.end}", "per_page": 20000}
        out: list[dict] = []
        page = 1
        while True:
            params["page"] = page
            data = self._get(url, params).json()
            if not isinstance(data, list) or len(data) < 2:
                raise RuntimeError(f"unexpected World Bank response for {indicator}: {str(data)[:200]}")
            out.extend(data[1] or [])
            if page >= int(data[0].get("pages", 1)):
                return out
            page += 1

    def download_worldbank(self, progress: ProgressFn) -> dict:
        countries = ";".join(config.ECONOMY_ISO + [config.WORLD])
        indicators: dict[str, dict] = {}
        codes = list(config.WB_INDICATORS)
        total = len(codes) + 2
        years_seen: set[int] = set()

        for k, code in enumerate(codes):
            progress(k / total, f"World Bank: {config.WB_INDICATORS[code]}")
            series: dict[str, dict[str, float]] = {}
            for row in self._wb_fetch(countries, code):
                if row.get("value") is None:
                    continue
                iso = row.get("countryiso3code") or row["country"]["id"]
                series.setdefault(iso, {})[row["date"]] = float(row["value"])
                years_seen.add(int(row["date"]))
            indicators[code] = {"label": config.WB_INDICATORS[code], "data": series}

        progress(len(codes) / total, "World Bank: country list")
        meta = self._get(f"{WB_BASE}/country", {"format": "json", "per_page": 400}).json()[1]
        real = {c["id"]: c["name"] for c in meta if c["region"]["value"] != "Aggregates"}

        progress((len(codes) + 1) / total, "World Bank: GDP of all countries")
        gdp_all: dict[str, dict[str, float]] = {}
        for row in self._wb_fetch("all", config.WB_ALL_COUNTRIES_INDICATOR):
            iso = row.get("countryiso3code")
            if row.get("value") is None or iso not in real:
                continue
            gdp_all.setdefault(iso, {})[row["date"]] = float(row["value"])

        _write_json_atomic(config.WORLDBANK_FILE, {
            "indicators": indicators,
            "gdp_all_countries": gdp_all,
            "country_names": real,
        })
        return {"years": sorted(years_seen), "file": config.WORLDBANK_FILE.name,
                "notes": f"{len(codes)} indicators for {len(config.ECONOMY_ISO)} economies + world; "
                         f"GDP for {len(gdp_all)} countries."}

    # -------------------------------------------------------------- Comtrade
    def download_comtrade(self, progress: ProgressFn) -> dict:
        codes = ",".join(str(e[1]) for e in config.ECONOMIES)
        years = list(range(self.start, self.end + 1))
        result: dict[str, list] = {}
        for k, year in enumerate(years):
            progress(k / len(years), f"UN Comtrade: bilateral exports {year}")
            params = {"reporterCode": codes, "partnerCode": codes, "period": str(year),
                      "cmdCode": "TOTAL", "flowCode": "X"}
            data = self._get(COMTRADE_BASE, params).json()
            if data.get("error"):
                raise RuntimeError(data["error"])
            rows = []
            for r in data.get("data") or []:
                rep = config.M49_TO_ISO.get(r.get("reporterCode"))
                par = config.M49_TO_ISO.get(r.get("partnerCode"))
                val = r.get("primaryValue")
                if rep and par and rep != par and val:
                    rows.append([rep, par, float(val)])
            if rows:
                result[str(year)] = rows
            self._sleep(3.5)  # the public preview API is rate-limited
        if not result:
            raise RuntimeError("no trade data returned")
        _write_json_atomic(config.TRADE_FILE, {"flow": "exports (reporter -> partner), US$",
                                               "years": result})
        return {"years": sorted(int(y) for y in result), "file": config.TRADE_FILE.name,
                "notes": "Merchandise exports as reported by the exporter (HS TOTAL). "
                         "The most recent year may be incomplete."}

    # ---------------------------------------------------------- Natural Earth
    def download_land(self, progress: ProgressFn) -> dict:
        progress(0, "Natural Earth: land polygons")
        r = self._get(LAND_URL)
        geo = r.json()
        _write_json_atomic(config.LAND_FILE, geo)
        return {"years": [], "file": config.LAND_FILE.name, "notes": "Base map for the trade view."}


def main(argv=None):
    p = argparse.ArgumentParser(description="Download public macro data for world-macro.")
    p.add_argument("--start", type=int, default=config.DEFAULT_START_YEAR)
    p.add_argument("--end", type=int, default=config.DEFAULT_END_YEAR)
    p.add_argument("--sources", nargs="+", default=["worldbank", "comtrade", "naturalearth"],
                   choices=["worldbank", "comtrade", "naturalearth"])
    a = p.parse_args(argv)
    d = Downloader(a.start, a.end)
    d.run(a.sources)
    for e in d.errors:
        print("ERROR:", e)


if __name__ == "__main__":
    main()
