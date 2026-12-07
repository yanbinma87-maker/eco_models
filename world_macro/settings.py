"""User settings persisted to data/settings.json."""
from __future__ import annotations

import json

from . import config

DEFAULTS = {
    "seconds_per_year": 8.0,
    "loop_current_year": False,
    "grid_columns": 2,
    "visible_views": ["sector", "trade", "gdp_race", "gov_priorities"],
    "sector_max_edges": 60,
    "trade_max_edges": 50,
    "fps": 30,
    "download_start_year": config.DEFAULT_START_YEAR,
    "download_end_year": config.DEFAULT_END_YEAR,
}


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            self.update(json.loads(config.SETTINGS_FILE.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            pass

    def save(self):
        config.SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        config.SETTINGS_FILE.write_text(json.dumps(self, indent=2), encoding="utf-8")
