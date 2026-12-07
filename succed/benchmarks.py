"""Place an entry multiple against disclosed SMB deal multiples (ExitValue.ai index, CC BY 4.0).

Never imputes: if the sub-vertical and EV bracket has no published cell (n >= 10), the answer is
"no benchmark". Mostly US data: treat as weaker evidence for LatAm and Spain.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import Optional

from . import config

DATA = Path(__file__).resolve().parent.parent / "data" / "benchmarks" / "smb_multiples_2026-10.csv"
SOURCE = "M&A Multiples Index, ExitValue.ai (github.com/nickcals/multiples), Oct 2026, CC BY 4.0"
BRACKETS = [(5, "under_5m_ev"), (25, "5m_25m_ev"), (100, "25m_100m_ev"), (500, "100m_500m_ev"), (1e12, "over_500m_ev")]


@lru_cache(maxsize=1)
def _rows() -> list[dict]:
    with open(DATA, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def bracket(ev_usd_m: float) -> str:
    return next(b for mx, b in BRACKETS if ev_usd_m < mx)


def lookup(sector: str, ev_usd_m: float, metric: str = "ev_ebitda") -> Optional[dict]:
    sub = config.load("benchmark_sector_map").get(sector.lower())
    if not sub:
        return None
    br = bracket(ev_usd_m)
    for r in _rows():
        if r["sub_vertical"] == sub and r["size_bracket"] == br and r["metric"] == metric:
            return {"sub_vertical": sub, "bracket": br, "metric": metric, "n": int(r["n"]),
                    "p25": float(r["p25"]), "p50": float(r["p50"]), "p75": float(r["p75"]), "source": SOURCE}
    return {"sub_vertical": sub, "bracket": br, "metric": metric, "n": 0, "source": SOURCE,
            "note": "no published cell (fewer than 10 disclosed deals); nothing imputed"}


def position(sector: str, ev_usd_m: float, entry_multiple: float) -> dict:
    b = lookup(sector, ev_usd_m)
    if b is None:
        return {"benchmark": None, "position": "unmapped sector: no benchmark"}
    if not b.get("n"):
        rev = lookup(sector, ev_usd_m, "ev_revenue")
        ctx = ({"ev_revenue_context": rev} if rev and rev.get("n") else {})
        return {"benchmark": b, "position": "no EV/EBITDA benchmark for this sub-vertical and size", **ctx}
    m = entry_multiple
    pos = ("below p25 (cheap vs. disclosed deals: check why)" if m < b["p25"] else
           "p25-p50" if m <= b["p50"] else "p50-p75" if m <= b["p75"] else
           "above p75 (expensive vs. disclosed deals)")
    return {"benchmark": b, "entry_multiple": m, "position": pos}
