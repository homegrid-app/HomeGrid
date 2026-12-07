"""Lampade e piante, aggiunte dopo che i mobili sono già al loro posto.

È un secondo passaggio: non sposta né fa scartare nessun mobile. Quelle da terra
vanno lungo i muri nei punti rimasti liberi, quelle piccole sopra un mobile.
"""

from __future__ import annotations

import random

from .layout import CLEARANCE, front_zone
from .models import Item, Placement, Rect, Room

FLOOR = {"floor_lamp", "plant"}
SURFACE = {"table_lamp", "small_plant"}
CATEGORIES = FLOOR | SURFACE

# su quali mobili si appoggia, dal preferito
SUPPORTS = {
    "table_lamp": ("nightstand", "desk", "dresser", "tv_unit"),
    "small_plant": (
        "coffee_table", "dresser", "tv_unit", "table", "bookcase", "desk",
        "nightstand", "kitchen_unit",
    ),
}
MAX_SUPPORT_HEIGHT = 140  # più in alto non si arriva e non si vedrebbe
# la lampada da terra sta vicino a dove ci si siede o ci si corica
LIT = ("sofa", "armchair", "bed", "desk")
STEP = 5  # passo di ricerca lungo i muri (cm)
GAP = 3  # aria tra una lampada o pianta da terra e il mobile accanto (cm)


def _centre(rect: Rect) -> tuple[float, float]:
    return rect.x + rect.w / 2, rect.y + rect.d / 2


def _wall_spots(item: Item, room: Room):
    """Posizioni a filo di un muro: (x, y, rotazione, muro)."""
    for wall, rotation in (("north", 0), ("east", 90), ("south", 180), ("west", 270)):
        probe = Placement(item, 0, 0, rotation, wall).rect
        max_x, max_y = room.width - probe.w, room.depth - probe.d
        if max_x < 0 or max_y < 0:
            continue
        horizontal = wall in ("north", "south")
        limit = max_x if horizontal else max_y
        steps = [i * STEP for i in range(int(limit // STEP) + 1)]
        if steps[-1] != limit:
            steps.append(limit)
        for along in steps:
            if horizontal:
                yield along, 0 if wall == "north" else max_y, rotation, wall
            else:
                yield 0 if wall == "west" else max_x, along, rotation, wall


def _on_floor(room: Room, item: Item, placed: list[Placement], rng) -> Placement | None:
    furniture = [p for p in placed if p.support is None]
    # corpi allargati di poco e spazio davanti ai mobili, che deve restare libero
    taken = [
        Rect(r.x - GAP, r.y - GAP, r.w + 2 * GAP, r.d + 2 * GAP)
        for r in (p.rect for p in furniture)
    ]
    for p in furniture:
        zone = front_zone(p, CLEARANCE.get(p.item.category, 0))
        if zone is not None:
            taken.append(zone)
    taken += [o.zone(room.width, room.depth) for o in room.openings if o.blocks(item.height)]
    lit = [_centre(p.rect) for p in furniture if p.item.category in LIT]
    corners = [(x, y) for x in (0, room.width) for y in (0, room.depth)]
    targets = lit if item.category == "floor_lamp" and lit else corners
    size = room.width + room.depth
    best = None
    for x, y, rotation, wall in _wall_spots(item, room):
        candidate = Placement(item, x, y, rotation, wall)
        rect = candidate.rect
        if any(rect.overlaps(other) for other in taken):
            continue
        cx, cy = _centre(rect)
        near = min(abs(cx - tx) + abs(cy - ty) for tx, ty in targets)
        score = near / size + rng.random() * 0.03
        if best is None or score < best[0]:
            best = score, candidate
    return best[1] if best else None


def _plan_point(support: Placement, u: float, v: float) -> tuple[float, float]:
    """Punto del piano di un mobile: u lungo la larghezza, v da dietro (0) a davanti (1)."""
    r = support.rect
    return {
        0: (r.x + r.w * u, r.y + r.d * v),
        90: (r.x + r.w * (1 - v), r.y + r.d * u),
        180: (r.x + r.w * (1 - u), r.y + r.d * (1 - v)),
        270: (r.x + r.w * v, r.y + r.d * (1 - u)),
    }[support.rotation]


def _spots(item: Item, support: Placement, rng) -> list[tuple[float, float]]:
    kind = support.item.category
    if kind in ("table", "coffee_table"):
        return [(0.5, 0.5), (0.3, 0.5), (0.7, 0.5)]
    if kind == "nightstand":
        return [(0.5, 0.4), (0.3, 0.4), (0.7, 0.4)]
    # sugli altri verso un'estremità e il fondo: il centro serve (TV, scrivania)
    ends = [0.12, 0.88]
    rng.shuffle(ends)
    return [(u, 0.35) for u in (*ends, 0.5, 0.3, 0.7)]


def _on_furniture(room: Room, item: Item, placed: list[Placement], rng) -> Placement | None:
    order = SUPPORTS[item.category]
    load = {i: 0 for i in range(len(placed))}
    for p in placed:
        if p.support is not None:
            load[p.support] += 1
    supports = [
        (load[index], order.index(p.item.category), rng.random(), index)
        for index, p in enumerate(placed)
        if p.support is None
        and p.item.category in order
        and p.item.height <= MAX_SUPPORT_HEIGHT
        and "lavello" not in p.item.name.lower()
    ]
    # prima i mobili ancora vuoti, poi in ordine di preferenza
    for _, _, _, index in sorted(supports):
        support = placed[index]
        probe = Placement(item, 0, 0, support.rotation, None).rect
        base = support.rect
        if probe.w > base.w or probe.d > base.d:
            continue
        for u, v in _spots(item, support, rng):
            cx, cy = _plan_point(support, u, v)
            x = min(max(cx - probe.w / 2, base.x), base.x + base.w - probe.w)
            y = min(max(cy - probe.d / 2, base.y), base.y + base.d - probe.d)
            candidate = Placement(
                item, x, y, support.rotation, None, support.item.height, index
            )
            if not any(
                p.support == index and p.rect.overlaps(candidate.rect) for p in placed
            ):
                return candidate
    return None


def decorate(
    room: Room, furniture: list[Placement], items: list[Item], seed: int
) -> tuple[list[Placement], list[Item]]:
    """Ritorna (mobili più decorazioni, decorazioni che non hanno trovato posto).

    I mobili restano i primi della lista, invariati. Stesso seme, stesso risultato.
    """
    rng = random.Random(f"{seed}-decor")
    placed = list(furniture)
    unplaced: list[Item] = []
    # prima quelle da terra; tra loro le lampade, che hanno un posto preciso
    order = ("floor_lamp", "plant", "table_lamp", "small_plant")
    for item in sorted(items, key=lambda i: order.index(i.category)):
        find = _on_floor if item.category in FLOOR else _on_furniture
        spot = find(room, item, placed, rng)
        if spot is None:
            unplaced.append(item)
        else:
            placed.append(spot)
    return placed, unplaced
