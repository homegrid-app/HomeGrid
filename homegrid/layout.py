"""Motore di disposizione: regole semplici più casualità controllata da un seme.

Coordinate: origine nell'angolo in alto a sinistra, x verso destra, y verso il
basso. Muro nord: y = 0.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .models import Item, Placement, Rect, Room

# Spazio libero da lasciare davanti al mobile (cm).
CLEARANCE = {
    "bed": 50,
    "wardrobe": 60,
    "sofa": 40,
    "armchair": 40,
    "desk": 70,
    "dresser": 50,
    "bookcase": 40,
    "tv_unit": 40,
    "kitchen_unit": 90,
    "fridge": 80,
    "nightstand": 0,
}
CHAIR_SPACE = 60  # attorno al tavolo, per metterci una sedia
TOGETHER = {"kitchen_unit", "fridge"}  # stanno meglio uno accanto all'altro
WALL_CATEGORIES = {
    "bed", "wardrobe", "sofa", "desk", "dresser", "bookcase",
    "tv_unit", "kitchen_unit", "fridge", "nightstand", "armchair",
}
# chi va vicino a chi: il compagno può occupare lo spazio libero del principale
COMPANIONS = {
    "nightstand": ("bed",),
    "chair": ("desk", "table"),
    "coffee_table": ("sofa",),
}
WALLS = {"north": 0, "east": 90, "south": 180, "west": 270}

WALL_STEP = 10  # passo di ricerca lungo i muri (cm)
SLIDE_STEP = 5  # passo con cui una sedia scorre lungo il lato del tavolo (cm)
GRID_POINTS = 25  # punti per asse per i mobili lontani dai muri
ATTEMPTS = 30
# oltre questo numero di posizioni esaminate non si iniziano altri tentativi:
# limita il tempo senza usare l'orologio, quindi il risultato resta ripetibile
MAX_CANDIDATES = 150_000
# il modello addestrato riguarda le migliori posizioni per le regole più altrettante a caso
MODEL_POOL = 20
# il modello è lento: nelle stanze troppo piene i tentativi successivi usano solo le regole
MODEL_ATTEMPTS = 3


@dataclass
class _Placed:
    placement: Placement
    zone: Rect | None  # spazio libero davanti, se rispettato

    def __post_init__(self):
        # punti di riferimento per i compagni, calcolati una volta sola
        rect = self.placement.rect
        self.center = _center(rect)
        self.front = _center(front_zone(self.placement, 30) or rect)


@dataclass
class Result:
    placements: list[Placement]
    unplaced: list[Item]
    reduced_clearance: list[Item]
    modelled: bool = False  # disposizione ottenuta con il modello


def front_zone(placement: Placement, size: float) -> Rect | None:
    if size <= 0:
        return None
    r = placement.rect
    return {
        0: Rect(r.x, r.y + r.d, r.w, size),
        90: Rect(r.x - size, r.y, size, r.d),
        180: Rect(r.x, r.y - size, r.w, size),
        270: Rect(r.x + r.w, r.y, size, r.d),
    }[placement.rotation]


def _steps(limit: float, step: float) -> list[float]:
    """0, step, 2*step ... più la posizione esattamente a filo del lato opposto."""
    if limit < 0:
        return []
    values = [i * step for i in range(int(limit // step) + 1)]
    if values[-1] != limit:
        values.append(limit)
    return values


def _candidates(item: Item, room: Room):
    """Posizioni da provare: (x, y, rotazione, muro, larghezza, profondità)."""
    against_wall = item.category in WALL_CATEGORIES
    for wall, rotation in WALLS.items():
        # per i mobili liberi senza "fronte" 180 e 270 sono doppioni di 0 e 90
        if not against_wall and item.category not in COMPANIONS and rotation >= 180:
            continue
        w, d = item.width, item.depth
        if rotation in (90, 270):
            w, d = d, w
        max_x, max_y = room.width - w, room.depth - d
        if max_x < 0 or max_y < 0:
            continue
        if not against_wall:
            step_x = max(WALL_STEP, max_x / GRID_POINTS)
            step_y = max(WALL_STEP, max_y / GRID_POINTS)
            for x in _steps(max_x, step_x):
                for y in _steps(max_y, step_y):
                    yield x, y, rotation, None, w, d
        elif wall in ("north", "south"):
            y = 0 if wall == "north" else max_y
            for x in _steps(max_x, WALL_STEP):
                yield x, y, rotation, wall, w, d
        else:
            x = 0 if wall == "west" else max_x
            for y in _steps(max_y, WALL_STEP):
                yield x, y, rotation, wall, w, d


def _slots(item: Item, room: Room, placed: list[_Placed]):
    """Posti naturali di sedie, tavolini e cucina, nello stesso formato di _candidates."""
    if item.category == "chair":
        yield from _seats(item, room, placed, slide=False)
    elif item.category in TOGETHER:
        yield from _run_ends(item, room, placed)
    elif item.category == "coffee_table":
        for parent in _parents(item, placed):
            r = parent.placement.rect
            rotation = parent.placement.rotation
            w, d = item.width, item.depth
            if rotation in (90, 270):
                w, d = d, w
            gap = CLEARANCE["sofa"]
            x = {90: r.x - gap - w, 270: r.x + r.w + gap}.get(rotation, r.x + (r.w - w) / 2)
            y = {0: r.y + r.d + gap, 180: r.y - gap - d}.get(rotation, r.y + (r.d - d) / 2)
            if Rect(x, y, w, d).inside(room.width, room.depth):
                yield x, y, rotation, None, w, d


def _seats(item: Item, room: Room, placed: list[_Placed], slide: bool):
    """Posti a sedere: sedia a filo del tavolo o della scrivania, rivolta verso di loro.

    Con `slide` la sedia può stare in qualsiasi punto del lato, non solo in quelli ideali.
    """
    for parent in _parents(item, placed):
        kind = parent.placement.item.category
        r = parent.placement.rect
        front = (parent.placement.rotation + 180) % 360
        # alla scrivania si sta solo davanti, al tavolo su tutti i lati
        for rotation in (front,) if kind == "desk" else tuple(WALLS.values()):
            w, d = item.width, item.depth
            if rotation in (90, 270):
                w, d = d, w
            horizontal = rotation in (0, 180)
            side, size = (r.w, w) if horizontal else (r.d, d)
            if slide:
                # il centro della sedia resta sempre dentro il lato
                offsets = [o - size / 2 for o in _steps(side, SLIDE_STEP)]
            else:
                two = kind == "table" and side >= 2 * size
                offsets = [side * part - size / 2 for part in ((0.25, 0.75) if two else (0.5,))]
            for offset in offsets:
                if horizontal:
                    x = r.x + offset
                    y = r.y - d if rotation == 0 else r.y + r.d
                else:
                    y = r.y + offset
                    x = r.x - w if rotation == 270 else r.x + r.w
                if Rect(x, y, w, d).inside(room.width, room.depth):
                    yield x, y, rotation, None, w, d


def _slides(item: Item, room: Room, placed: list[_Placed]):
    return _seats(item, room, placed, slide=True)


def _run_ends(item: Item, room: Room, placed: list[_Placed]):
    """Le due estremità dei mobili da cucina già appoggiati a un muro."""
    for other in placed:
        wall = other.placement.wall
        if other.placement.item.category not in TOGETHER or wall is None:
            continue
        rotation = WALLS[wall]
        r = other.placement.rect
        w, d = item.width, item.depth
        if rotation in (90, 270):
            w, d = d, w
        if wall in ("north", "south"):
            y = 0 if wall == "north" else room.depth - d
            spots = ((r.x - w, y), (r.x + r.w, y))
        else:
            x = 0 if wall == "west" else room.width - w
            spots = ((x, r.y - d), (x, r.y + r.d))
        for x, y in spots:
            if Rect(x, y, w, d).inside(room.width, room.depth):
                yield x, y, rotation, wall, w, d


def _breaks(placements: list[Placement]) -> int:
    """In quanti punti la cucina è interrotta: 0 se i suoi mobili si toccano tutti."""
    groups: list[list[Rect]] = []
    for placement in placements:
        if placement.item.category not in TOGETHER:
            continue
        r = placement.rect
        joined = [r]
        apart = []
        for group in groups:
            near = any(
                r.x <= o.x + o.w + 1 and o.x <= r.x + r.w + 1
                and r.y <= o.y + o.d + 1 and o.y <= r.y + r.d + 1
                for o in group
            )
            if near:
                joined += group
            else:
                apart.append(group)
        groups = [*apart, joined]
    return max(len(groups) - 1, 0)


def _parents(item: Item, placed: list[_Placed]) -> list[_Placed]:
    wanted = COMPANIONS.get(item.category, ())
    return [p for p in placed if p.placement.item.category in wanted]


def _obstacles(item: Item, room: Room, placed: list[_Placed]):
    """Rettangoli (x1, y1, x2, y2) da evitare per l'ingombro e per lo spazio davanti."""
    companion_of = COMPANIONS.get(item.category, ())
    bodies = [_box(p.placement.rect) for p in placed]
    zones = [
        _box(p.zone)
        for p in placed
        if p.zone is not None and p.placement.item.category not in companion_of
    ]
    # porte e finestre vietano solo l'ingombro: lo spazio davanti può passarci
    openings = [
        _box(o.zone(room.width, room.depth)) for o in room.openings if o.blocks(item.height)
    ]
    return bodies + zones + openings, bodies


def _box(rect: Rect) -> tuple[float, float, float, float]:
    # il piccolo margine fa sì che toccarsi sul bordo non conti
    return rect.x + 1e-6, rect.y + 1e-6, rect.x + rect.w - 1e-6, rect.y + rect.d - 1e-6


def _hits(x: float, y: float, w: float, d: float, boxes) -> bool:
    for x1, y1, x2, y2 in boxes:
        if x < x2 and x1 < x + w and y < y2 and y1 < y + d:
            return True
    return False


def _center(rect: Rect) -> tuple[float, float]:
    return rect.x + rect.w / 2, rect.y + rect.d / 2


def _score(candidate: Placement, room: Room, placed: list[_Placed], rng: random.Random) -> float:
    """Più basso è meglio. La parte casuale è ciò che produce varianti diverse."""
    cx, cy = _center(candidate.rect)
    size = room.width + room.depth
    parents = _parents(candidate.item, placed)
    if parents:
        def distance(parent: _Placed) -> float:
            if candidate.item.category == "nightstand":
                # accanto alla testata: stesso muro, il più vicino possibile
                same_wall = candidate.wall == parent.placement.wall
                px, py = parent.center
                return abs(cx - px) + abs(cy - py) + (0 if same_wall else size)
            px, py = parent.front
            facing = (candidate.rotation - parent.placement.rotation) % 360 == 180
            return abs(cx - px) + abs(cy - py) + (0 if facing else 20)

        return min(map(distance, parents)) / size + rng.random() * 0.02
    if candidate.item.category in TOGETHER:
        others = [p for p in placed if p.placement.item.category in TOGETHER]
        if others:
            near = min(abs(cx - p.center[0]) + abs(cy - p.center[1]) for p in others)
            return near / size + rng.random() * 0.02
    if candidate.wall is not None:
        # preferisce gli angoli, così il centro resta libero
        if candidate.wall in ("north", "south"):
            gap = min(candidate.x, room.width - candidate.x - candidate.rect.w)
        else:
            gap = min(candidate.y, room.depth - candidate.y - candidate.rect.d)
        return gap / size + rng.random() * 0.25
    off_center = abs(cx - room.width / 2) + abs(cy - room.depth / 2)
    score = off_center / size + rng.random() * 0.15
    if candidate.item.category == "table":
        score += _blocked_sides(candidate.rect, room, placed)
    return score


def _blocked_sides(table: Rect, room: Room, placed: list[_Placed]) -> int:
    """Quanti lati del tavolo non hanno posto per una sedia."""
    x, y, w, d = table.x, table.y, table.w, table.d
    sides = (
        Rect(x, y - CHAIR_SPACE, w, CHAIR_SPACE),
        Rect(x, y + d, w, CHAIR_SPACE),
        Rect(x - CHAIR_SPACE, y, CHAIR_SPACE, d),
        Rect(x + w, y, CHAIR_SPACE, d),
    )
    taken = [p.placement.rect for p in placed] + [p.zone for p in placed if p.zone]
    taken += [o.zone(room.width, room.depth) for o in room.openings if o.kind == "door"]
    return sum(
        not side.inside(room.width, room.depth) or any(side.overlaps(r) for r in taken)
        for side in sides
    )


def _pick(scored: list, room: Room, placed: list[_Placed], rng: random.Random, model):
    """La posizione da usare: la migliore per le regole oppure, se c'è, per il modello."""
    if model is None or scored[0][2].item.category not in model.categories:
        return min(scored)
    scored.sort()
    pool, rest = scored[:MODEL_POOL], scored[MODEL_POOL:]
    pool += rng.sample(rest, min(MODEL_POOL, len(rest)))
    others = [p.placement for p in placed]
    # un po' di caso, perché "rimescola" deve poter cambiare qualcosa
    return max(pool, key=lambda s: model.score(s[2], room, others) + rng.random() * 0.1)


def _attempt(
    room: Room, items: list[Item], rng: random.Random, model=None
) -> tuple[Result, int]:
    def order(item: Item):
        # prima i mobili a muro, poi i tavoli, poi i compagni; dentro ogni
        # gruppo i più grandi per primi, con un po' di caso
        if item.category in COMPANIONS:
            group = 2
        else:
            group = 0 if item.category in WALL_CATEGORIES else 1
        # il frigorifero chiude la fila: va messo dopo le basi
        return group, item.category == "fridge", -item.width * item.depth * rng.uniform(0.6, 1.4)

    seated = any(i.category in COMPANIONS["chair"] for i in items)

    placed: list[_Placed] = []
    unplaced: list[Item] = []
    reduced: list[Item] = []
    failed: set[str] = set()  # se un pezzo non ci sta, non ci sta nemmeno il gemello
    examined = 0
    for item in sorted(items, key=order):
        clearance = CLEARANCE.get(item.category, 0)
        best = None
        if item.id not in failed:
            sizes = (clearance, 0) if clearance else (0,)
            # prima i posti naturali (se esistono), poi una posizione qualsiasi.
            # Una sedia con un tavolo o una scrivania sta lì o resta fuori
            sources = (_slots, _slides) if item.category == "chair" and seated else (_slots, None)
            searches = [(size, source) for source in sources for size in sizes]
            for size, source in searches:
                blocked, bodies = _obstacles(item, room, placed)
                positions = source(item, room, placed) if source else _candidates(item, room)
                scored = []
                for x, y, rotation, wall, w, d in positions:
                    examined += 1
                    if _hits(x, y, w, d, blocked):
                        continue
                    candidate = Placement(item, x, y, rotation, wall)
                    zone = front_zone(candidate, size)
                    if zone is not None and (
                        not zone.inside(room.width, room.depth)
                        or _hits(zone.x, zone.y, zone.w, zone.d, bodies)
                    ):
                        continue
                    if source:
                        score = rng.random()
                    else:
                        score = _score(candidate, room, placed, rng)
                    scored.append((score, len(scored), candidate, zone))
                if scored:
                    _, _, candidate, zone = _pick(scored, room, placed, rng, model)
                    best = _Placed(candidate, zone)
                    if size < clearance:
                        reduced.append(item)
                    break
        if best is None:
            failed.add(item.id)
            unplaced.append(item)
        else:
            placed.append(best)
    return Result([p.placement for p in placed], unplaced, reduced), examined


def generate(room: Room, items: list[Item], seed: int, model=None) -> Result:
    """Prova più disposizioni e tiene la migliore. Stesso seme, stesso risultato."""
    rng = random.Random(seed)
    best = None
    best_key = None
    total = 0
    for number in range(ATTEMPTS):
        used = model if number < MODEL_ATTEMPTS else None
        result, examined = _attempt(room, items, rng, used)
        result.modelled = used is not None
        total += examined
        breaks = _breaks(result.placements)
        key = (
            len(result.unplaced),
            sum(i.width * i.depth for i in result.unplaced),
            len(result.reduced_clearance),
            breaks,
        )
        if best_key is None or key < best_key:
            best, best_key = result, key
        perfect = not result.unplaced and not result.reduced_clearance and not breaks
        if perfect or total >= MAX_CANDIDATES:
            break
    errors = validate(room, best.placements)
    if errors:  # non deve succedere: meglio fermarsi che mostrare un layout sbagliato
        raise RuntimeError("invalid layout: " + "; ".join(errors))
    return best


def validate(room: Room, placements: list[Placement]) -> list[str]:
    """Controllo indipendente: fuori stanza, sovrapposti, davanti a porte o finestre.

    Un oggetto appoggiato su un mobile deve stare dentro il suo piano; si
    sovrappone solo a quello.
    """
    errors = []
    for index, first in enumerate(placements):
        if not first.rect.inside(room.width, room.depth):
            errors.append(f"{first.item.id} is outside the room")
        if first.support is not None:
            base = placements[first.support].rect
            r = first.rect
            if not Rect(r.x - base.x, r.y - base.y, r.w, r.d).inside(base.w, base.d):
                errors.append(f"{first.item.id} overhangs the piece holding it")
        for opening in room.openings:
            zone = opening.zone(room.width, room.depth)
            # ciò che sta su un mobile segue il mobile, già controllato
            if (
                first.support is None
                and opening.blocks(first.item.height)
                and first.rect.overlaps(zone)
            ):
                name = "la porta" if opening.kind == "door" else "la finestra"
                errors.append(f"{first.item.id} blocks {name} on the {opening.wall} wall")
        for other, second in enumerate(placements[index + 1 :], index + 1):
            if first.support == other or second.support == index:
                continue
            if first.rect.overlaps(second.rect):
                errors.append(f"{first.item.id} si sovrappone a {second.item.id}")
    return errors
