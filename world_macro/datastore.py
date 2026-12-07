"""Loads downloaded data and gives the models convenient, gap-filled access."""
from __future__ import annotations

import json
import math

from . import config
from .download import load_manifest


def _load(path):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
    return None


class DataStore:
    def __init__(self):
        self.reload()

    def reload(self):
        self.wb = _load(config.WORLDBANK_FILE) or {}
        self.trade = _load(config.TRADE_FILE) or {}
        self.land = _load(config.LAND_FILE)
        self.manifest = load_manifest()
        self._indicators = self.wb.get("indicators", {})
        self._trade_years = {int(y): rows for y, rows in self.trade.get("years", {}).items()}

    # ----------------------------------------------------------- availability
    @property
    def has_data(self) -> bool:
        return bool(self._indicators)

    def coverage(self) -> dict[str, list[int]]:
        """Dataset label -> years that have data. Used by the timeline panel."""
        cov: dict[str, list[int]] = {}
        if self._indicators:
            groups = {
                "World GDP & spending (WB)": ["NY.GDP.MKTP.CD", "NE.CON.PRVT.CD", "NE.CON.GOVT.CD"],
                "Military (WB/SIPRI)": ["MS.MIL.XPND.CD"],
                "Health & education (WB)": ["SH.XPD.GHED.GD.ZS", "SE.XPD.TOTL.GD.ZS"],
            }
            for label, codes in groups.items():
                yrs = set()
                for c in codes:
                    yrs |= {int(y) for y in self._indicators.get(c, {}).get("data", {}).get(config.WORLD, {})}
                cov[label] = sorted(yrs)
            all_gdp = self.wb.get("gdp_all_countries", {})
            cov["GDP all countries (WB)"] = sorted({int(y) for s in all_gdp.values() for y in s})
        if self._trade_years:
            cov["Bilateral trade (Comtrade)"] = sorted(self._trade_years)
        return cov

    def year_range(self) -> tuple[int, int]:
        yrs = [y for ys in self.coverage().values() for y in ys]
        if not yrs:
            return config.DEFAULT_START_YEAR, config.DEFAULT_END_YEAR
        return min(yrs), max(yrs)

    # ---------------------------------------------------------------- series
    def series(self, code: str, iso: str) -> dict[int, float]:
        raw = self._indicators.get(code, {}).get("data", {}).get(iso, {})
        return {int(y): v for y, v in raw.items()}

    def value(self, code: str, iso: str, year: int, default: float | None = None) -> float | None:
        """Value for a year; nearest available year if missing (flat extrapolation)."""
        s = self.series(code, iso)
        if not s:
            return default
        if year in s:
            return s[year]
        nearest = min(s, key=lambda y: (abs(y - year), -y))
        return s[nearest]

    def value_t(self, code: str, iso: str, t: float, default: float | None = None) -> float | None:
        """Continuous-time value: annual figures are placed at mid-year and linearly interpolated."""
        y0 = math.floor(t - 0.5)
        w = (t - 0.5) - y0
        a = self.value(code, iso, y0, default)
        b = self.value(code, iso, y0 + 1, default)
        if a is None or b is None:
            return a if b is None else b
        return a + (b - a) * w

    def gdp_all_t(self, t: float) -> dict[str, float]:
        y0 = math.floor(t - 0.5)
        w = (t - 0.5) - y0
        out = {}
        for iso, s in self.wb.get("gdp_all_countries", {}).items():
            a, b = s.get(str(y0)), s.get(str(y0 + 1))
            if a is None and b is None:
                continue
            a = b if a is None else a
            b = a if b is None else b
            out[iso] = a + (b - a) * w
        return out

    def country_name(self, iso: str) -> str:
        return config.ECONOMY_NAME.get(iso) or self.wb.get("country_names", {}).get(iso, iso)

    # ----------------------------------------------------------------- trade
    def trade_year(self, year: int) -> dict[tuple[str, str], float]:
        if not self._trade_years:
            return {}
        if year not in self._trade_years:
            year = min(self._trade_years, key=lambda y: (abs(y - year), -y))
        return {(a, b): v for a, b, v in self._trade_years[year]}

    def trade_t(self, t: float) -> dict[tuple[str, str], float]:
        y0 = math.floor(t - 0.5)
        w = (t - 0.5) - y0
        a, b = self.trade_year(y0), self.trade_year(y0 + 1)
        keys = set(a) | set(b)
        return {k: a.get(k, b.get(k, 0)) * (1 - w) + b.get(k, a.get(k, 0)) * w for k in keys}
