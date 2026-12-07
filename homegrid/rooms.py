"""Tipi di stanza e scelta automatica dei mobili."""

from __future__ import annotations

import random

from . import colors
from .models import Item, Room

# (categoria, quantità, indispensabile). L'ordine è l'ordine di priorità.
ROOM_TYPES: dict[str, list[tuple[str, int, bool]]] = {
    "bedroom": [
        ("bed", 1, True),
        ("wardrobe", 1, True),
        ("nightstand", 2, False),
        ("dresser", 1, False),
        ("desk", 1, False),
        ("chair", 1, False),
        ("table_lamp", 2, False),
        ("plant", 1, False),
        ("small_plant", 1, False),
    ],
    "living_room": [
        ("sofa", 1, True),
        ("tv_unit", 1, True),
        ("coffee_table", 1, False),
        ("bookcase", 1, False),
        ("armchair", 1, False),
        ("floor_lamp", 1, False),
        ("plant", 1, False),
        ("small_plant", 2, False),
    ],
    "kitchen": [
        ("kitchen_unit", 4, True),
        ("fridge", 1, True),
        ("table", 1, False),
        ("chair", 4, False),
        ("plant", 1, False),
        ("small_plant", 1, False),
    ],
    "study": [
        ("desk", 1, True),
        ("chair", 1, True),
        ("bookcase", 2, False),
        ("dresser", 1, False),
        ("table_lamp", 1, False),
        ("plant", 1, False),
        ("small_plant", 2, False),
    ],
}


def fits(item: Item, room: Room) -> bool:
    return (item.width <= room.width and item.depth <= room.depth) or (
        item.depth <= room.width and item.width <= room.depth
    )


def candidates(
    room: Room, category: str, catalog_items: list[Item], max_item: float | None
) -> list[Item]:
    """Prodotti di una categoria che entrano nella stanza e nel prezzo massimo."""
    return [
        item
        for item in catalog_items
        if item.category == category
        and fits(item, room)
        and (max_item is None or item.price <= max_item)
    ]


MODULE = 60  # larghezza della base da cucina standard (cm)


def _modules(pool: list[Item]) -> list[Item]:
    """Le basi con cui comporre una cucina: moduli standard, senza pezzi ad angolo."""
    straight = [i for i in pool if "angolare" not in i.name.lower()] or pool
    return [i for i in straight if i.width == MODULE] or straight


def _is_sink(item: Item) -> bool:
    return "lavello" in item.name.lower()


def _taste(room: Room, item: Item, palette: tuple[str, ...]) -> float:
    if not palette:
        return colors.harmony(room.wall_color, item.color)
    distance = colors.palette_distance(item.color, palette)
    return 8 * max(0.0, 1 - distance / colors.PALETTE_REACH)


def choose_items(
    room: Room,
    wanted: list[tuple[str, int, bool]],
    catalog_items: list[Item],
    rng: random.Random,
    max_total: float | None = None,
    max_item: float | None = None,
    spent: float = 0,
    palette: tuple[str, ...] = (),
    preferred: set[str] | frozenset[str] = frozenset(),
) -> tuple[list[Item], list[dict]]:
    """Sceglie un mobile per ogni categoria richiesta, rispettando il budget.

    Prima mette da parte il costo minimo dei mobili indispensabili, poi sceglie
    in ordine di priorità tra quelli che restano acquistabili, premiando
    l'abbinamento con il colore delle pareti oppure, se c'è, la vicinanza alla
    palette scelta (che conta molto più del caso). Se tra i prodotti acquistabili
    ce ne sono di `preferred` (quelli con un modello 3D), sceglie solo tra quelli.
    Ritorna (mobili scelti, categorie saltate con il motivo).
    """
    pools = {c: candidates(room, c, catalog_items, max_item) for c, _, _ in wanted}

    # un elemento per ogni pezzo, indispensabili davanti
    slots = [(c, required) for c, quantity, required in wanted for _ in range(quantity)]
    slots.sort(key=lambda slot: not slot[1])

    def cheapest(category: str) -> float:
        pool = pools[category]
        if category == "kitchen_unit" and pool:
            pool = _modules(pool)
        return min((item.price for item in pool), default=0)

    chosen: list[Item] = []
    skipped: list[dict] = []
    same_category: dict[str, Item] = {}
    total = spent
    for index, (category, required) in enumerate(slots):
        pool = pools[category]
        if not pool:
            skipped.append({"category": category, "reason": "no suitable product"})
            continue
        role = category
        if category == "kitchen_unit":
            # la prima base è quella del lavello (se c'è), le altre sono tutte uguali
            pool = _modules(pool)
            sinks = [i for i in pool if _is_sink(i)]
            if sinks and not any(_is_sink(i) for i in chosen):
                pool, role = sinks, "sink"
            else:
                pool = [i for i in pool if not _is_sink(i)] or pool
        if max_total is not None:
            reserve = sum(cheapest(c) for c, req in slots[index + 1 :] if req)
            affordable = [i for i in pool if total + i.price + reserve <= max_total]
            if not affordable and required:
                # la riserva non basta per tutti: si compra almeno questo
                affordable = [i for i in pool if total + i.price <= max_total]
            pool = affordable
        if not pool:
            skipped.append({"category": category, "reason": "over budget"})
            continue
        pool = [i for i in pool if i.id in preferred] or pool
        previous = same_category.get(role)
        if previous in pool and category != "small_plant":
            pick = previous  # pezzi ripetuti (sedie, comodini) tutti uguali
        else:
            pick = max(pool, key=lambda i: _taste(room, i, palette) + rng.random())
        same_category[role] = pick
        chosen.append(pick)
        total += pick.price
    return chosen, skipped
