"""Controllo del budget totale e per singolo mobile."""

from __future__ import annotations

from .models import Item


def report(items: list[Item], max_total: float | None = None, max_item: float | None = None) -> dict:
    total = round(sum(item.price for item in items), 2)
    over_items = [
        {"id": item.id, "price": item.price}
        for item in items
        if max_item is not None and item.price > max_item
    ]
    over_total = max_total is not None and total > max_total
    return {
        "total": total,
        "max_total": max_total,
        "max_item": max_item,
        "remaining": None if max_total is None else round(max_total - total, 2),
        "over_total": over_total,
        "over_items": over_items,
        "ok": not over_total and not over_items,
    }
