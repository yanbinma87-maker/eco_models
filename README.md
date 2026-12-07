# World Macro: how money flows

An animated desktop app (Python + PySide6) that shows how money moves through the world economy. It uses free public data.

## Setup on a new computer

You need **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/); on Windows, tick *Add Python to PATH* during installation) and **Git**.

**Windows** (Command Prompt or PowerShell):

```
git clone https://github.com/yanbinma87-maker/eco_models.git
cd eco_models
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m world_macro
```

**macOS / Linux**:

```
git clone https://github.com/yanbinma87-maker/eco_models.git
cd eco_models
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m world_macro
```

The `.venv` folder holds the installed packages (about 250 MB). It is not part of the repository, so every computer creates its own with the steps above.

The repository already contains downloaded data in `data/`, so the app works straight away. To get the latest figures, use **Settings ▸ Download / refresh data…**. This needs an internet connection and takes about 2 minutes.

## Run

Once set up, start the app from the project folder (on macOS/Linux use `.venv/bin/` instead of `.venv\Scripts\`):

```
.venv\Scripts\python -m world_macro           # the app
.venv\Scripts\python -m world_macro.download  # (optional) download data from the command line
```

To get the latest code on a computer that is already set up, run `git pull`. If `requirements.txt` changed, run the `pip install` line again.

## Screen

The screen is a grid of model cells. One timeline drives all of them (Play/Pause, speed, *Loop current year*, slider). Double-click a cell to maximise it, and press Esc to go back to the grid.

| Model | What it shows | Data |
|---|---|---|
| Money flows between categories | Households, Government and 14 industries. Dots move from the payer to the payee. | World Bank WDI plus a Leontief input-output model |
| Trade between major economies | Merchandise exports between 16 economies, drawn on a world map | UN Comtrade (public preview API) |
| GDP race | The top 15 economies by nominal GDP | World Bank |
| Government priorities | Military, public health and education spending as a % of GDP | World Bank (SIPRI / WHO / UNESCO) |

Under the timeline there is a strip that shows which years each dataset covers (click it to jump to a year) and a line that lists the sources with the date each was retrieved.

## Menus

- **Settings ▸ Download / refresh data…**: pick the year range and sources and download again. Each source is replaced only if its download succeeds.
- **Settings ▸ Playback & display…**: FPS, the number of flows drawn, grid columns, and which models are shown.
- **Settings ▸ Data sources…** and **Open data folder**
- **Help ▸ Methodology…**

## Categories

- Your categories: food, clothing, shelter, transportation, communication, education, entertainment, medical, government, military, infrastructure, raw materials.
- Added: **Households** (they earn wages and profits and do the consumer spending), **Energy**, **Manufacturing & machinery** (what industries buy, e.g. food → machinery) and **Finance & investment** (which carries savings into construction and equipment).

## Honest caveats

- All sources are **annual**. Values inside a year are interpolated linearly between mid-year points.
- The totals in the category model come from data: consumption, government spending, investment, military, health and education. The links *between* industries (`TECH_COEF`), the household budget shares and the investment splits are rounded **structural assumptions** in `world_macro/models/sector_flow.py`. Edit them freely. A good next step is to replace them with real OECD ICIO input-output tables.
- Trade covers goods only, as reported by the exporter. The most recent year may be incomplete.

## Adding a model

Subclass `ModelView` (`world_macro/ui/views/base.py`), implement `paint_model(painter, rect)` using `self.t` (year as a float) and `self.clock` (seconds, for particles), and register the class in `world_macro/ui/views/__init__.py`. 
