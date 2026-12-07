"""Punto d'ingresso unico: richiesta (dict JSON) -> risposta (dict JSON)."""

from __future__ import annotations

import math
import random
import time

from . import budget, colors, decor, layout, rooms
from .catalog import Catalog
from .models import WALL_NAMES, Opening, Room

MIN_SIDE, MAX_SIDE = 100, 2000  # cm
MAX_PIECES = 30
MAX_QUANTITY = 10
MAX_OPENINGS = 12
MAX_PALETTE = 6
# tipo -> (larghezza, davanzale, altezza) se non indicati
OPENING_DEFAULTS = {"door": (90, 0, 210), "window": (120, 90, 120)}
RETRIES = 3  # nuove scelte se un mobile scelto in automatico non entra


class RequestError(ValueError):
    """Richiesta sbagliata: il messaggio si può mostrare all'utente."""


def _object(value, name: str) -> dict:
    if not isinstance(value, dict):
        raise RequestError(f"'{name}' must be an object")
    return value


def _number(value, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RequestError(f"'{name}' must be a number")
    if not low <= value <= high or not math.isfinite(value):
        raise RequestError(f"'{name}' must be between {low:g} and {high:g}")
    return value


def _optional_money(data: dict, key: str) -> float | None:
    if data.get(key) is None:
        return None
    return _number(data[key], f"budget.{key}", 0, 1_000_000)


def _parse_openings(entries, width: float, depth: float) -> tuple[Opening, ...]:
    if entries is None:
        return ()
    if not isinstance(entries, list) or len(entries) > MAX_OPENINGS:
        raise RequestError(f"'room.openings' must be a list of at most {MAX_OPENINGS} entries")
    openings: list[Opening] = []
    for entry in entries:
        entry = _object(entry, "room.openings[]")
        kind, wall = entry.get("type"), entry.get("wall")
        if kind not in ("door", "window"):
            raise RequestError("an opening's 'type' must be 'door' or 'window'")
        if wall not in WALL_NAMES:
            raise RequestError(f"'wall' must be one of: {', '.join(WALL_NAMES)}")
        default_width, default_sill, default_height = OPENING_DEFAULTS[kind]
        length = width if wall in ("north", "south") else depth
        size = _number(entry.get("width", default_width), "openings.width", 30, 400)
        offset = _number(entry.get("offset"), "openings.offset", 0, MAX_SIDE)
        if offset + size > length:
            raise RequestError(f"the opening runs past the {wall} wall, which is {length:g} cm long")
        sill = 0
        if kind == "window":
            sill = _number(entry.get("sill", default_sill), "openings.sill", 0, 250)
        height = _number(entry.get("height", default_height), "openings.height", 30, 300)
        if any(
            o.wall == wall and offset < o.offset + o.width and o.offset < offset + size
            for o in openings
        ):
            raise RequestError(f"two openings overlap on the {wall} wall")
        openings.append(Opening(kind, wall, offset, size, sill, height))
    return tuple(openings)


def _parse_room(data) -> Room:
    data = _object(data, "room")
    room_type = data.get("type")
    if not isinstance(room_type, str) or room_type not in rooms.ROOM_TYPES:
        raise RequestError(f"'room.type' must be one of: {', '.join(rooms.ROOM_TYPES)}")
    try:
        wall_color = colors.normalize(data.get("wall_color", "#ffffff"))
    except ValueError as error:
        raise RequestError(str(error)) from error
    width = _number(data.get("width"), "room.width", MIN_SIDE, MAX_SIDE)
    depth = _number(data.get("depth"), "room.depth", MIN_SIDE, MAX_SIDE)
    openings = _parse_openings(data.get("openings"), width, depth)
    return Room(width, depth, room_type, wall_color, openings)


def _parse_wishes(entries, catalog: Catalog):
    """Divide le richieste in mobili precisi (id) e categorie da far scegliere.

    Ogni categoria si può chiedere in qualunque tipo di stanza.
    """
    if not isinstance(entries, list) or len(entries) > MAX_PIECES:
        raise RequestError(f"'items' must be a list of at most {MAX_PIECES} entries")
    fixed, wanted = [], []
    # quelle del catalogo, più quelle delle stanze anche se rimaste senza prodotti
    known = {item.category for item in catalog.all()}
    known |= {c for defaults in rooms.ROOM_TYPES.values() for c, _, _ in defaults}
    for entry in entries:
        entry = _object(entry, "items[]")
        quantity = entry.get("quantity", 1)
        if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
            raise RequestError(f"'quantity' must be a whole number from 1 to {MAX_QUANTITY}")
        if isinstance(entry.get("id"), str):
            item = catalog.get(entry["id"])
            if item is None:
                raise RequestError(f"unknown product: {entry['id']}")
            fixed.extend([item] * quantity)
        elif isinstance(entry.get("category"), str):
            if entry["category"] not in known:
                raise RequestError(f"unknown category: {entry['category']}")
            wanted.append((entry["category"], quantity, True))
        else:
            raise RequestError("every entry in 'items' needs 'id' or 'category'")
    if len(fixed) + sum(q for _, q, _ in wanted) > MAX_PIECES:
        raise RequestError(f"too many pieces (at most {MAX_PIECES})")
    return fixed, wanted


def _parse_palette(entries) -> tuple[str, ...]:
    if entries is None:
        return ()
    if not isinstance(entries, list) or len(entries) > MAX_PALETTE:
        raise RequestError(f"'palette' must be a list of at most {MAX_PALETTE} colours")
    try:
        return tuple(dict.fromkeys(colors.normalize(entry) for entry in entries))
    except ValueError as error:
        raise RequestError(str(error)) from error


def _family(name: str) -> str:
    """IKEA product family (\"TAXÅSKLINT\"), without the Italian description after the dash."""
    return name.split(" - ")[0].strip()


def generate(request: dict, catalog: Catalog, model=None, models3d=None) -> dict:
    """`models3d` è l'insieme degli id che hanno un modello 3D vero."""
    started = time.perf_counter()
    request = _object(request, "richiesta")
    room = _parse_room(request.get("room"))
    limits = _object(request.get("budget") or {}, "budget")
    max_total = _optional_money(limits, "total")
    max_item = _optional_money(limits, "per_item")
    chosen_palette = _parse_palette(request.get("palette"))

    seed = request.get("seed")
    if seed is None:
        seed = random.randrange(1_000_000_000)
    elif type(seed) is not int:
        raise RequestError("'seed' must be a whole number")

    if request.get("items"):
        fixed, wanted = _parse_wishes(request["items"], catalog)
    else:
        fixed, wanted = [], rooms.ROOM_TYPES[room.type]

    catalog_items = catalog.all()
    if request.get("use_model") is False:
        model = None

    models3d = models3d or {}
    preferred = set(models3d) if request.get("prefer_models") is True else set()

    best = None
    excluded: set[str] = set()
    for _ in range(RETRIES + 1):
        chosen, skipped = rooms.choose_items(
            room,
            wanted,
            [i for i in catalog_items if i.id not in excluded],
            random.Random(seed),
            max_total,
            max_item,
            spent=sum(item.price for item in fixed),
            palette=chosen_palette,
            preferred=preferred,
        )
        furniture = [i for i in fixed + chosen if i.category not in decor.CATEGORIES]
        result = layout.generate(room, furniture, seed, model)
        # meglio più mobili piazzati; a parità, meno mobili rimasti fuori
        key = (len(result.placements), -len(result.unplaced))
        if best is None or key > best[0]:
            best = key, chosen, skipped, result
        rejected = {i.id for i in result.unplaced} & {i.id for i in chosen}
        if not rejected:
            break
        excluded |= rejected  # si riprova senza i prodotti troppo ingombranti
    _, chosen, skipped, result = best

    # secondo passaggio: lampade e piante non spostano né fanno scartare i mobili
    extras = [i for i in fixed + chosen if i.category in decor.CATEGORIES]
    placements, left_out = decor.decorate(room, result.placements, extras, seed)
    errors = layout.validate(room, placements)
    if errors:  # non deve succedere: meglio fermarsi che mostrare un layout sbagliato
        raise RuntimeError("invalid layout: " + "; ".join(errors))
    unplaced = result.unplaced + left_out

    placed_items = [p.item for p in placements]
    contrast_report = []
    for item in {i.id: i for i in placed_items}.values():
        ratio = colors.contrast(room.wall_color, item.color)
        distance = (
            colors.palette_distance(item.color, chosen_palette) if chosen_palette else None
        )
        contrast_report.append(
            {
                "id": item.id,
                "ratio": round(ratio, 2),
                "passes": ratio >= colors.MIN_CONTRAST,
                "harmony": round(colors.harmony(room.wall_color, item.color), 2),
                "in_palette": None if distance is None else distance <= colors.PALETTE_LIMIT,
            }
        )

    warnings = [
        f"Less free space in front of {_family(item.name)}" for item in result.reduced_clearance
    ]
    if any(c["in_palette"] is False for c in contrast_report):
        warnings.append("Some pieces are far from the chosen palette")
    warnings += [
        f"{_family(name)} takes {width:g} × {depth:g} cm: its 3D model is larger than the catalog size"
        for name, width, depth in sorted(
            {(i.name, i.width, i.depth) for i in placed_items if i.from_model}
        )
    ]
    if result.unplaced:
        warnings.append("Some pieces do not fit in the room")
    if left_out:
        warnings.append("No good spot was found for some lamps or plants")

    return {
        "seed": seed,
        "room": room.to_dict(),
        "placements": [
            {
                **p.to_dict(),
                "model": f"/models/{p.item.id}.glb" if p.item.id in models3d else None,
            }
            for p in placements
        ],
        "unplaced": [item.to_dict() for item in unplaced],
        "skipped": skipped,
        "budget": budget.report(placed_items, max_total, max_item),
        "colors": {
            "palette": colors.palette(room.wall_color),
            "chosen": list(chosen_palette),
            "text_on_wall": colors.text_color(room.wall_color),
            "min_contrast": colors.MIN_CONTRAST,
            "items": contrast_report,
        },
        "warnings": warnings,
        "model": {
            "used": result.modelled
            and any(i.category in model.categories for i in placed_items),
            "categories": sorted(model.categories) if model else [],
        },
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
    }
