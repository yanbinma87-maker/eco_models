"""Shared constants: paths, economies, indicators, data-source metadata."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

WORLDBANK_FILE = DATA_DIR / "worldbank.json"
TRADE_FILE = DATA_DIR / "trade.json"
LAND_FILE = DATA_DIR / "land.geojson"
MANIFEST_FILE = DATA_DIR / "manifest.json"
SETTINGS_FILE = DATA_DIR / "settings.json"

DEFAULT_START_YEAR = 2000
DEFAULT_END_YEAR = 2024

# Major economies used by the trade map, government-priority chart, etc.
# (ISO3, UN M49 code used by UN Comtrade, display name, lon, lat)
ECONOMIES = [
    ("USA", 842, "United States", -98.0, 39.0),
    ("CHN", 156, "China", 104.0, 35.0),
    ("JPN", 392, "Japan", 138.0, 37.0),
    ("DEU", 276, "Germany", 10.5, 51.0),
    ("IND", 699, "India", 79.0, 22.0),
    ("GBR", 826, "United Kingdom", -2.0, 54.0),
    ("FRA", 251, "France", 2.5, 46.5),
    ("ITA", 380, "Italy", 12.5, 42.5),
    ("CAN", 124, "Canada", -106.0, 57.0),
    ("BRA", 76, "Brazil", -52.0, -10.0),
    ("RUS", 643, "Russia", 90.0, 61.0),
    ("KOR", 410, "South Korea", 128.0, 36.5),
    ("MEX", 484, "Mexico", -102.0, 23.5),
    ("AUS", 36, "Australia", 134.0, -25.0),
    ("NLD", 528, "Netherlands", 5.3, 52.2),
    ("SAU", 682, "Saudi Arabia", 45.0, 24.0),
]
ECONOMY_ISO = [e[0] for e in ECONOMIES]
M49_TO_ISO = {e[1]: e[0] for e in ECONOMIES}
ECONOMY_NAME = {e[0]: e[2] for e in ECONOMIES}
ECONOMY_LONLAT = {e[0]: (e[3], e[4]) for e in ECONOMIES}

WORLD = "WLD"

# World Bank WDI indicators downloaded for the major economies and the world aggregate.
WB_INDICATORS = {
    "NY.GDP.MKTP.CD": "GDP (current US$)",
    "NE.CON.PRVT.CD": "Household final consumption (current US$)",
    "NE.CON.GOVT.CD": "Government final consumption (current US$)",
    "NE.GDI.TOTL.CD": "Gross capital formation (current US$)",
    "NE.EXP.GNFS.CD": "Exports of goods and services (current US$)",
    "NE.IMP.GNFS.CD": "Imports of goods and services (current US$)",
    "MS.MIL.XPND.CD": "Military expenditure (current US$)",
    "MS.MIL.XPND.GD.ZS": "Military expenditure (% of GDP)",
    "SH.XPD.CHEX.GD.ZS": "Current health expenditure (% of GDP)",
    "SH.XPD.GHED.GD.ZS": "Government health expenditure (% of GDP)",
    "SE.XPD.TOTL.GD.ZS": "Government expenditure on education (% of GDP)",
    "GC.TAX.TOTL.GD.ZS": "Tax revenue (% of GDP)",
    "NV.AGR.TOTL.CD": "Agriculture, forestry, fishing value added (current US$)",
    "NV.IND.MANF.CD": "Manufacturing value added (current US$)",
    "NY.GDP.TOTL.RT.ZS": "Total natural resources rents (% of GDP)",
    "SP.POP.TOTL": "Population",
}
# This one is downloaded for every country (for the GDP race chart).
WB_ALL_COUNTRIES_INDICATOR = "NY.GDP.MKTP.CD"

SOURCES = {
    "worldbank": {
        "name": "World Bank - World Development Indicators",
        "url": "https://api.worldbank.org/v2/",
        "license": "CC BY 4.0",
    },
    "comtrade": {
        "name": "UN Comtrade (public preview API) - bilateral merchandise exports",
        "url": "https://comtradeapi.un.org/public/v1/preview/",
        "license": "UN Comtrade terms of use (free public preview)",
    },
    "naturalearth": {
        "name": "Natural Earth 1:110m land polygons",
        "url": "https://github.com/nvkelso/natural-earth-vector",
        "license": "Public domain",
    },
}
