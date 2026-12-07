"""Spend caps and a ledger. Caps from config/budgets.yaml, overridable per cycle only by a named human."""
from __future__ import annotations

from typing import Optional

from . import config


class OverCap(RuntimeError):
    def __init__(self, resource: str, amount: float, cap: float):
        super().__init__(f"OVER_CAP {resource}: {amount} > cap {cap}")
        self.resource, self.amount, self.cap = resource, amount, cap


def caps(overrides: Optional[dict] = None) -> dict:
    c = dict(config.load("budgets")["caps"])
    c.update(overrides or {})
    return c


def unit_cost(item: str) -> float:
    return float(config.load("budgets")["unit_costs_usd"][item])


def check(resource: str, amount: float, overrides: Optional[dict] = None) -> dict:
    c = caps(overrides)
    if resource not in c:
        raise KeyError(f"unknown budget resource: {resource}")
    if amount > c[resource]:
        raise OverCap(resource, amount, c[resource])
    return {"resource": resource, "amount": amount, "cap": c[resource], "ok": True}
