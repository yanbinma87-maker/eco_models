"""World money flows between spending categories.

How the numbers are built (per year, world aggregate):

1. Final demand comes from World Bank data:
   - Households spend household final consumption (NE.CON.PRVT.CD). Their health
     spending = (total health - government health) % GDP; the rest is split with
     HOUSEHOLD_BUDGET shares.
   - Government spends on Military (MS.MIL.XPND.CD), Medical (SH.XPD.GHED.GD.ZS),
     Education (SE.XPD.TOTL.GD.ZS); the remainder of government consumption is
     administration (public wages -> Households, plus some purchases).
   - Investment (gross capital formation, NE.GDI.TOTL.CD): a public share goes from
     Government to Infrastructure; the private part is channelled through Finance
     into Shelter (construction), Manufacturing (machinery) and Infrastructure.
2. Industries buy from each other. Industry output X solves the Leontief model
   X = (I - A)^-1 f, using the approximate technical coefficients in TECH_COEF.
   The money industry j pays industry i is A[i, j] * X[j].
3. Each industry's value added goes to Government (taxes, sized so the government
   budget balances) and to Households (wages & profits).

TECH_COEF, HOUSEHOLD_BUDGET and the investment splits are *structural
assumptions* (rounded, roughly in line with global input-output tables such as
OECD ICIO). Edit them below to experiment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from .. import config

# ----------------------------------------------------------------- categories
# key, label, group, color
CATEGORIES = [
    ("households", "Households", "agents", "#e8e8e8"),
    ("government", "Government", "society", "#9b7ede"),
    ("food", "Food", "needs", "#f4a259"),
    ("clothing", "Clothing", "needs", "#f7c873"),
    ("shelter", "Shelter & construction", "needs", "#e07a5f"),
    ("transport", "Transportation", "needs", "#d1495b"),
    ("communication", "Communication", "addons", "#4cc9f0"),
    ("education", "Education", "addons", "#4895ef"),
    ("entertainment", "Entertainment", "addons", "#7bdff2"),
    ("medical", "Medical", "addons", "#56cfe1"),
    ("military", "Military", "society", "#8d99ae"),
    ("infrastructure", "Infrastructure", "society", "#b5838d"),
    ("raw", "Raw materials", "society", "#a3b18a"),
    # Suggested additions
    ("energy", "Energy", "extra", "#ffd166"),
    ("manufacturing", "Manufacturing & machinery", "extra", "#06d6a0"),
    ("finance", "Finance & investment", "extra", "#90be6d"),
]
KEYS = [c[0] for c in CATEGORIES]
IDX = {k: i for i, k in enumerate(KEYS)}
INDUSTRIES = KEYS[2:]  # everything except households / government
N = len(KEYS)

GROUP_LABELS = {
    "needs": "Basic needs", "addons": "Add-ons", "society": "Society",
    "extra": "Suggested", "agents": "Agents",
}

# ---------------------------------------------------- structural assumptions
# TECH_COEF[buyer][supplier] = US$ bought from supplier per US$ of buyer output.
TECH_COEF = {
    "food":           {"raw": .22, "energy": .04, "manufacturing": .07, "transport": .05, "finance": .03, "food": .08, "communication": .01},
    "clothing":       {"raw": .10, "manufacturing": .20, "energy": .03, "transport": .04, "finance": .03, "clothing": .10},
    "shelter":        {"manufacturing": .18, "raw": .05, "energy": .02, "finance": .07, "transport": .02, "shelter": .04},
    "transport":      {"energy": .15, "manufacturing": .10, "finance": .04, "infrastructure": .03, "communication": .01, "transport": .08},
    "communication":  {"manufacturing": .12, "energy": .02, "finance": .04, "communication": .12, "entertainment": .02},
    "education":      {"shelter": .04, "energy": .02, "manufacturing": .03, "communication": .03, "finance": .02, "food": .02},
    "entertainment":  {"communication": .08, "manufacturing": .06, "food": .05, "energy": .02, "finance": .04, "entertainment": .08, "shelter": .03},
    "medical":        {"manufacturing": .18, "energy": .02, "food": .02, "finance": .03, "shelter": .03, "communication": .02, "medical": .05},
    "military":       {"manufacturing": .30, "energy": .05, "transport": .03, "communication": .03, "food": .02, "clothing": .01, "infrastructure": .02},
    "infrastructure": {"manufacturing": .20, "raw": .08, "energy": .05, "finance": .05, "shelter": .05, "transport": .02},
    "raw":            {"energy": .08, "manufacturing": .10, "transport": .04, "finance": .03, "raw": .06},
    "energy":         {"raw": .30, "manufacturing": .07, "transport": .04, "finance": .03, "energy": .10, "infrastructure": .03},
    "manufacturing":  {"raw": .15, "energy": .05, "manufacturing": .30, "transport": .04, "finance": .03, "communication": .01},
    "finance":        {"communication": .06, "shelter": .05, "finance": .12, "manufacturing": .02, "energy": .01},
}

# Shares of household consumption (excluding health, which comes from data).
HOUSEHOLD_BUDGET = {
    "food": .17, "clothing": .05, "shelter": .20, "transport": .10, "energy": .05,
    "communication": .03, "education": .02, "entertainment": .08, "finance": .07,
    "manufacturing": .08,  # durables: cars, furniture, appliances
}
GOV_ADMIN_SPLIT = {"households": .60, "manufacturing": .12, "communication": .08,
                   "shelter": .08, "finance": .06, "energy": .06}
PUBLIC_INVESTMENT_SHARE = .18          # of gross capital formation -> Gov -> Infrastructure
PRIVATE_INVESTMENT_SPLIT = {"shelter": .40, "manufacturing": .40, "infrastructure": .10, "communication": .10}

DEFAULTS = {  # used only if an indicator is missing entirely
    "health_total_pct": 10.0, "health_gov_pct": 6.0, "education_pct": 4.0,
}


@dataclass
class FlowYear:
    year: int
    flows: np.ndarray                   # flows[src, dst] in US$ (money moves src -> dst)
    gdp: float
    notes: list[str] = field(default_factory=list)

    @property
    def outflow(self):
        return self.flows.sum(axis=1)

    @property
    def inflow(self):
        return self.flows.sum(axis=0)


def _tech_matrix() -> np.ndarray:
    ind = {k: i for i, k in enumerate(INDUSTRIES)}
    A = np.zeros((len(INDUSTRIES), len(INDUSTRIES)))
    for buyer, inputs in TECH_COEF.items():
        for supplier, a in inputs.items():
            A[ind[supplier], ind[buyer]] = a
    return A


class SectorFlowModel:
    def __init__(self, store):
        self.store = store
        self._cache: dict[int, FlowYear] = {}

    def clear_cache(self):
        self._cache.clear()

    def year(self, y: int) -> FlowYear | None:
        if y not in self._cache:
            fy = self._compute(y)
            if fy is None:
                return None
            self._cache[y] = fy
        return self._cache[y]

    def at(self, t: float) -> FlowYear | None:
        """Interpolated flows at continuous time t (annual values centred mid-year)."""
        import math
        y0 = math.floor(t - 0.5)
        w = (t - 0.5) - y0
        a, b = self.year(y0), self.year(y0 + 1)
        if a is None or b is None:
            return a or b
        return FlowYear(year=int(t), flows=a.flows * (1 - w) + b.flows * w,
                        gdp=a.gdp * (1 - w) + b.gdp * w, notes=a.notes)

    # ---------------------------------------------------------------- compute
    def _compute(self, y: int) -> FlowYear | None:
        s, W = self.store, config.WORLD
        gdp = s.value("NY.GDP.MKTP.CD", W, y)
        if gdp is None:
            return None
        notes = []
        C = s.value("NE.CON.PRVT.CD", W, y, gdp * 0.56)
        G = s.value("NE.CON.GOVT.CD", W, y, gdp * 0.17)
        I = s.value("NE.GDI.TOTL.CD", W, y, gdp * 0.26)
        mil = s.value("MS.MIL.XPND.CD", W, y, gdp * 0.022)
        h_tot = s.value("SH.XPD.CHEX.GD.ZS", W, y, DEFAULTS["health_total_pct"]) / 100 * gdp
        h_gov = s.value("SH.XPD.GHED.GD.ZS", W, y, DEFAULTS["health_gov_pct"]) / 100 * gdp
        edu = s.value("SE.XPD.TOTL.GD.ZS", W, y, DEFAULTS["education_pct"]) / 100 * gdp

        F = np.zeros((N, N))  # final-demand + institutional flows [src, dst]
        H, Gv = IDX["households"], IDX["government"]

        # Households
        h_priv = max(h_tot - h_gov, 0.0)
        F[H, IDX["medical"]] += h_priv
        rest = max(C - h_priv, 0.0)
        tot_share = sum(HOUSEHOLD_BUDGET.values())
        for k, sh in HOUSEHOLD_BUDGET.items():
            F[H, IDX[k]] += rest * sh / tot_share

        # Government purchases
        gov_core = mil + h_gov + edu
        if gov_core > G:
            notes.append("military+health+education exceed government consumption; scaled down")
            sc = G / gov_core
            mil, h_gov, edu = mil * sc, h_gov * sc, edu * sc
        F[Gv, IDX["military"]] += mil
        F[Gv, IDX["medical"]] += h_gov
        F[Gv, IDX["education"]] += edu
        admin = max(G - mil - h_gov - edu, 0.0)
        for k, sh in GOV_ADMIN_SPLIT.items():
            F[Gv, IDX[k]] += admin * sh

        # Investment
        pub_inv = I * PUBLIC_INVESTMENT_SHARE
        priv_inv = I - pub_inv
        F[Gv, IDX["infrastructure"]] += pub_inv
        Fi = IDX["finance"]
        for k, sh in PRIVATE_INVESTMENT_SPLIT.items():
            F[Fi, IDX[k]] += priv_inv * sh

        # Final demand per industry (consumption + government + investment purchases)
        f = np.array([F[H, IDX[k]] + F[Gv, IDX[k]] + F[Fi, IDX[k]] for k in INDUSTRIES])

        # Savings channelled via finance (pass-through, not demand for financial services)
        F[H, Fi] += priv_inv

        A = _tech_matrix()
        X = np.linalg.solve(np.eye(len(INDUSTRIES)) - A, f)
        Z = A * X[np.newaxis, :]               # Z[supplier, buyer]
        va = X - Z.sum(axis=0)                 # value added per industry

        flows = F.copy()
        for jb, buyer in enumerate(INDUSTRIES):
            for is_, supplier in enumerate(INDUSTRIES):
                if Z[is_, jb] > 0:
                    flows[IDX[buyer], IDX[supplier]] += Z[is_, jb]

        # Value added -> taxes (balance government budget) & household income
        gov_spend = flows[Gv].sum()
        tax_rate = min(gov_spend / va.sum(), 0.9) if va.sum() > 0 else 0.0
        for j, k in enumerate(INDUSTRIES):
            flows[IDX[k], Gv] += va[j] * tax_rate
            flows[IDX[k], H] += va[j] * (1 - tax_rate)
        np.fill_diagonal(flows, 0.0)  # intra-sector purchases are not drawn
        return FlowYear(year=y, flows=flows, gdp=gdp, notes=notes)
