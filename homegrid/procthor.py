"""Converte le case di ProcTHOR-10K in stanze semplici per l'addestramento.

ProcTHOR-10K (Allen Institute for AI) contiene case generate da un programma.
Convenzioni misurate sui dati il 27/11/2026:
  - `position` è il centro dell'ingombro, in metri; y è l'altezza;
  - `boundingBox.x` è la larghezza (il retro), `.z` la profondità, fronte verso +z;
  - la rotazione di HomeGrid è l'opposto di quella di ProcTHOR;
  - porte e finestre si misurano dal primo punto del muro `wall0`.

Formato di uscita (JSONL, una stanza per riga), uguale per qualsiasi dataset:
  {"house": ..., "width": cm, "depth": cm, "openings": [...],
   "items": [{"category", "width", "depth", "height", "x", "y", "rotation"}]}
"""

from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
FOLDER = DATA / "procthor.nosync"

# tipo di ProcTHOR -> categoria di HomeGrid. Armadi (wardrobe) non esistono nel dataset.
TYPES = {
    "Bed": "bed", "Dresser": "dresser", "Desk": "desk", "Chair": "chair", "Sofa": "sofa",
    "ArmChair": "armchair", "TVStand": "tv_unit", "CoffeeTable": "coffee_table",
    "DiningTable": "table", "ShelvingUnit": "bookcase", "Fridge": "fridge",
    "SideTable": "nightstand", "CounterTop": "kitchen_unit",
}
ROOMS = ("Bedroom", "LivingRoom", "Kitchen")
WALL_SNAP = 15  # entro questa distanza un mobile si considera appoggiato (cm)


def category_of(asset: dict, room_type: str) -> str | None:
    kind = asset["objectType"]
    # un tavolino laterale è un comodino solo in camera
    if kind == "SideTable" and room_type != "Bedroom":
        return None
    # i piani a L e a isola non sono una singola base appoggiata al muro
    if kind == "CounterTop" and not asset["assetId"].startswith("Countertop_I_"):
        return None
    return TYPES.get(kind)


def load_assets(path: str | Path) -> dict:
    database = json.loads(Path(path).read_text(encoding="utf-8"))
    return {asset["assetId"]: asset for group in database.values() for asset in group}


def _rectangle(polygon: list):
    """(x0, x1, z0, z1) in metri se il pavimento è un rettangolo allineato agli assi."""
    if len(polygon) != 4:
        return None
    xs, zs = [p["x"] for p in polygon], [p["z"] for p in polygon]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    corners = {(abs(x - x0) < 0.01, abs(z - z0) < 0.01) for x, z in zip(xs, zs)
               if min(abs(x - x0), abs(x - x1)) < 0.01 and min(abs(z - z0), abs(z - z1)) < 0.01}
    return (x0, x1, z0, z1) if len(corners) == 4 else None


def _opening(entry: dict, kind: str, walls: dict, box) -> dict | None:
    x0, x1, z0, z1 = box
    wall = walls.get(entry.get("wall0"))
    if wall is None:
        return None
    a, b = wall["polygon"][:2]
    length = ((b["x"] - a["x"]) ** 2 + (b["z"] - a["z"]) ** 2) ** 0.5
    if length < 0.01:
        return None
    along_x = abs(b["x"] - a["x"]) > abs(b["z"] - a["z"])
    axis, low, high = ("x", x0, x1) if along_x else ("z", z0, z1)
    ends = [
        a[axis] + (b[axis] - a[axis]) / length * point["x"] for point in entry["holePolygon"]
    ]
    start, end = max(min(ends), low), min(max(ends), high)
    other, near, far = ("z", z0, z1) if along_x else ("x", x0, x1)
    if min(abs(a[other] - near), abs(a[other] - far)) > 0.1 or end - start < 0.3:
        return None
    first = abs(a[other] - near) <= abs(a[other] - far)
    name = ("north" if first else "south") if along_x else ("west" if first else "east")
    heights = [point["y"] for point in entry["holePolygon"]]
    return {
        "kind": kind,
        "wall": name,
        "offset": round((start - low) * 100, 1),
        "width": round((end - start) * 100, 1),
        "sill": round(max(0, min(heights)) * 100, 1) if kind == "window" else 0,
        "height": round((max(heights) - min(heights)) * 100, 1),
    }


def _item(piece: dict, asset: dict, category: str, box, stats: Counter) -> dict | None:
    x0, x1, z0, z1 = box
    width, depth = (x1 - x0) * 100, (z1 - z0) * 100
    turn, tilt = piece["rotation"]["y"], piece["rotation"].get("x", 0)
    quarter = round(turn / 90)
    if abs(turn - quarter * 90) > 10 or abs((tilt + 180) % 360 - 180) > 5:
        stats["mobili in diagonale o inclinati"] += 1
        return None
    rotation = (-quarter * 90) % 360
    size = asset["boundingBox"]
    w, h, d = size["x"] * 100, size["y"] * 100, size["z"] * 100
    fw, fd = (d, w) if rotation in (90, 270) else (w, d)
    left = (piece["position"]["x"] - x0) * 100 - fw / 2
    top = (piece["position"]["z"] - z0) * 100 - fd / 2
    x = min(max(left, 0), max(width - fw, 0))
    y = min(max(top, 0), max(depth - fd, 0))
    if fw > width + 20 or fd > depth + 20 or abs(left - x) > 25 or abs(top - y) > 25:
        stats["mobili fuori dalla stanza"] += 1
        return None
    back = {0: y, 90: width - x - fw, 180: depth - y - fd, 270: x}[rotation]
    stats[f"{category}: totale"] += 1
    stats[f"{category}: retro al muro"] += back <= WALL_SNAP
    return {
        "category": category,
        "width": round(w, 1), "depth": round(d, 1), "height": round(h, 1),
        "x": round(x, 1), "y": round(y, 1), "rotation": rotation,
    }


def convert_house(house: dict, assets: dict, stats: Counter, name: str = ""):
    """Genera le stanze rettangolari utilizzabili di una casa (bagni esclusi)."""
    walls = {w["id"]: w for w in house.get("walls", [])}
    for room in house.get("rooms", []):
        if room.get("roomType") not in ROOMS:
            continue
        stats["stanze"] += 1
        box = _rectangle(room["floorPolygon"])
        if box is None:
            stats["stanze non rettangolari"] += 1
            continue
        x0, x1, z0, z1 = box
        number = room["id"].split("|")[1]
        items = []
        # solo gli oggetti appoggiati a terra: quelli sopra altri mobili sono in "children"
        for piece in house.get("objects", []):
            if piece["id"].split("|")[1] != number:
                continue
            asset = assets.get(piece.get("assetId"))
            category = asset and category_of(asset, room["roomType"])
            if not category:
                continue
            position = piece["position"]
            if not (x0 <= position["x"] <= x1 and z0 <= position["z"] <= z1):
                stats["mobili fuori dalla stanza"] += 1
                continue
            item = _item(piece, asset, category, box, stats)
            if item:
                items.append(item)
        openings = []
        for key, kind in (("doors", "door"), ("windows", "window")):
            for entry in house.get(key, []):
                if room["id"] in (entry.get("room0"), entry.get("room1")):
                    opening = _opening(entry, kind, walls, box)
                    if opening:
                        openings.append(opening)
        width, depth = (x1 - x0) * 100, (z1 - z0) * 100
        if len(items) >= 2 and 100 <= width <= 2000 and 100 <= depth <= 2000:
            stats["stanze salvate"] += 1
            yield {
                "house": name,
                "width": round(width, 1),
                "depth": round(depth, 1),
                "openings": openings,
                "items": items,
            }


def prepare(houses: str | Path, assets: str | Path, out: str | Path,
            limit: int | None = None, log=print) -> int:
    """`houses` è il file train.jsonl.gz (o .jsonl), una casa per riga."""
    database = load_assets(assets)
    opener = gzip.open if str(houses).endswith(".gz") else open
    stats: Counter = Counter()
    count = 0
    with opener(houses, "rt", encoding="utf-8") as source, \
            open(out, "w", encoding="utf-8") as output:
        for number, line in enumerate(source):
            if limit and number >= limit:
                break
            try:
                for room in convert_house(json.loads(line), database, stats, str(number)):
                    output.write(json.dumps(room) + "\n")
                    count += 1
            except (ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
                stats[f"case illeggibili ({type(error).__name__})"] += 1
    for key, value in sorted(stats.items()):
        log(f"  {key}: {value}")
    return count
