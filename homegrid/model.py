"""Il modello di HomeGrid: una piccola rete neurale scritta da zero.

Dato un mobile e una posizione candidata risponde "quanto somiglia a una
posizione vista nei dati" (0..1). Si addestra distinguendo le posizioni vere di
un dataset da posizioni casuali possibili nella stessa stanza. Non propone
posizioni da sola: riordina quelle già valide trovate da layout.py.

Solo libreria standard: 32 ingressi, uno strato nascosto, un'uscita.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

from . import layout
from .models import Item, Opening, Placement, Rect, Room

PATH = Path(__file__).resolve().parent.parent / "data" / "model.json"
CATEGORIES = (
    "bed", "wardrobe", "nightstand", "dresser", "desk", "chair", "sofa", "armchair",
    "tv_unit", "coffee_table", "bookcase", "kitchen_unit", "fridge", "table",
)
# rispetto a quale mobile conta la posizione
PARTNERS = {
    "nightstand": ("bed",), "chair": ("desk", "table"), "coffee_table": ("sofa",),
    "tv_unit": ("sofa", "bed"), "sofa": ("tv_unit",), "armchair": ("sofa", "coffee_table"),
}
HIDDEN = 24
MIN_EXAMPLES = 200  # sotto questa soglia una categoria resta alle regole
# categorie in cui i dati di ProcTHOR portano a stanze peggiori di quelle a regole:
# - comodini: solo il 16% è vicino a un letto;
# - sedie e tavoli: il modello sparge le sedie e addossa il tavolo al muro;
# - cucina: i piani di ProcTHOR sono pezzi lunghi 122-244 cm, le basi IKEA moduli
#   da 20-180 cm da affiancare, cosa che il modello non ha mai visto
RULES_ONLY = {"nightstand", "chair", "table", "kitchen_unit", "fridge"}
_FRONT = {0: (0, 1), 90: (-1, 0), 180: (0, -1), 270: (1, 0)}


def _metres(value: float, cap: float = 4.0) -> float:
    return min(max(value / 100, 0), cap) / cap


def features(candidate: Placement, room: Room, placed: list[Placement]) -> list[float]:
    """Descrive la posizione dal punto di vista del mobile (non cambia ruotando la stanza)."""
    r = candidate.rect
    cx, cy = r.x + r.w / 2, r.y + r.d / 2
    fx, fy = _FRONT[candidate.rotation]
    rx, ry = -fy, fx  # direzione laterale
    gaps = {0: r.y, 90: room.width - r.x - r.w, 180: room.depth - r.y - r.d, 270: r.x}
    back, right, front, left = (
        gaps[(candidate.rotation + turn) % 360] for turn in (0, 90, 180, 270)
    )
    side_a, side_b = sorted((left, right))
    size = room.width + room.depth
    values = [
        _metres(back), float(back < 5), _metres(front),
        _metres(side_a), float(side_a < 5), _metres(side_b),
        (abs(cx - room.width / 2) + abs(cy - room.depth / 2)) / size,
        _metres(room.width * abs(fy) + room.depth * abs(fx), 8),  # larghezza del muro dietro
        _metres(candidate.item.width, 3),
        _metres(candidate.item.depth, 3),
    ]
    for kind in ("door", "window"):
        near, ahead = 1.0, 0.0
        for opening in room.openings:
            if opening.kind != kind:
                continue
            zone = opening.zone(room.width, room.depth)
            dx, dy = zone.x + zone.w / 2 - cx, zone.y + zone.d / 2 - cy
            distance = _metres(math.hypot(dx, dy))
            if distance < near:
                near, ahead = distance, (dx * fx + dy * fy) / (math.hypot(dx, dy) or 1)
        values += [near, ahead]
    partner = None
    wanted = PARTNERS.get(candidate.item.category, ())
    others = [p for p in placed if p.item.category in wanted]
    if others:
        partner = min(others, key=lambda p: math.dist(layout._center(p.rect), (cx, cy)))
    if partner:
        px, py = layout._center(partner.rect)
        dx, dy = cx - px, cy - py
        pfx, pfy = _FRONT[partner.rotation]
        distance = math.hypot(dx, dy) or 1
        values += [
            1.0,
            _metres(distance),
            max(-1, min(1, (dx * pfx + dy * pfy) / 200)),  # davanti o dietro al compagno
            _metres(abs(dx * -pfy + dy * pfx)),  # di lato
            -(dx * fx + dy * fy) / distance,  # 1 se gli sta rivolto contro
            float((candidate.rotation - partner.rotation) % 360 == 180),
            float(candidate.rotation == partner.rotation),
        ]
    else:
        values += [0.0] * 7
    nearest, ahead_free, same = 1.0, 1.0, 0.0
    for other in placed:
        o = other.rect
        gap = math.hypot(
            max(o.x - r.x - r.w, r.x - o.x - o.w, 0), max(o.y - r.y - r.d, r.y - o.y - o.d, 0)
        )
        nearest = min(nearest, _metres(gap))
        ox, oy = layout._center(o)
        ahead, side = (ox - cx) * fx + (oy - cy) * fy, abs((ox - cx) * rx + (oy - cy) * ry)
        if ahead > 0 and side < (candidate.item.width + max(o.w, o.d)) / 2:
            ahead_free = min(ahead_free, _metres(gap))
        if other.item.category == candidate.item.category:
            same = max(same, 1 - _metres(gap))
    values += [nearest, ahead_free, same, min(len(placed), 8) / 8]
    return values


FEATURES = 10 + 4 + 7 + 4


def _inputs(candidate: Placement, room: Room, placed: list[Placement]) -> list[float]:
    category = candidate.item.category
    return features(candidate, room, placed) + [float(category == c) for c in CATEGORIES]


class Network:
    """Percettrone con uno strato nascosto (tanh) e uscita logistica, ottimizzato con Adam."""

    def __init__(self, inputs: int, hidden: int = HIDDEN, seed: int = 0):
        rng = random.Random(seed)
        spread = 1 / math.sqrt(inputs)
        # ogni riga di `first` è un neurone nascosto, con il termine fisso in coda
        self.first = [
            [rng.uniform(-spread, spread) for _ in range(inputs)] + [0.0] for _ in range(hidden)
        ]
        self.last = [rng.uniform(-0.2, 0.2) for _ in range(hidden)] + [0.0]
        self._moments = None
        self._steps = 0

    def _forward(self, x: list[float]):
        # molti ingressi valgono zero: saltarli rende tutto parecchio più veloce
        active = [(i, v) for i, v in enumerate(x) if v]
        hidden = []
        for row in self.first:
            total = row[-1]
            for i, v in active:
                total += row[i] * v
            hidden.append(math.tanh(total))
        total = self.last[-1] + sum(w * h for w, h in zip(self.last, hidden))
        total = max(-30.0, min(30.0, total))
        return active, hidden, 1 / (1 + math.exp(-total))

    def predict(self, x: list[float]) -> float:
        return self._forward(x)[2]

    def learn(self, x: list[float], target: float, rate: float = 0.003) -> float:
        """Un passo di discesa del gradiente su un esempio. Ritorna l'errore."""
        if self._moments is None:
            self._moments = [
                [[0.0] * len(row), [0.0] * len(row)] for row in [*self.first, self.last]
            ]
        active, hidden, output = self._forward(x)
        error = output - target  # derivata della log-loss rispetto al totale
        self._steps += 1
        step = rate * math.sqrt(1 - 0.999**self._steps) / (1 - 0.9**self._steps)

        def adam(weights, moments, index, gradient):
            mean, square = moments
            mean[index] = 0.9 * mean[index] + 0.1 * gradient
            square[index] = 0.999 * square[index] + 0.001 * gradient * gradient
            weights[index] -= step * mean[index] / (math.sqrt(square[index]) + 1e-8)

        for n, h in enumerate(hidden):
            delta = error * self.last[n] * (1 - h * h)
            row, moments = self.first[n], self._moments[n]
            for i, v in active:
                adam(row, moments, i, delta * v)
            adam(row, moments, len(row) - 1, delta)
        for n, h in enumerate([*hidden, 1.0]):
            adam(self.last, self._moments[-1], n, error * h)
        return -math.log(max(output if target else 1 - output, 1e-12))


class Model:
    def __init__(self, network: Network, categories: set[str], info: dict):
        self.network = network
        self.categories = categories
        self.info = info

    def score(self, candidate: Placement, room: Room, placed: list[Placement]) -> float:
        return self.network.predict(_inputs(candidate, room, placed))

    def save(self, path: str | Path = PATH) -> None:
        data = {
            "features": FEATURES,
            "inputs": list(CATEGORIES),
            "categories": sorted(self.categories),
            "info": self.info,
            "first": self.network.first,
            "last": self.network.last,
        }
        path = Path(path)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data), encoding="utf-8")
        temporary.replace(path)


def load(path: str | Path = PATH) -> Model | None:
    """None se non c'è un modello. ValueError se il file non è compatibile."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["features"] != FEATURES or data["inputs"] != list(CATEGORIES):
            raise ValueError("addestrato con ingressi diversi: va rifatto")
        network = Network(FEATURES + len(CATEGORIES), len(data["first"]))
        size = FEATURES + len(CATEGORIES) + 1
        if any(len(row) != size for row in data["first"]) or len(data["last"]) != len(
            data["first"]
        ) + 1:
            raise ValueError("dimensioni dei pesi sbagliate")
        network.first, network.last = data["first"], data["last"]
        return Model(network, set(data["categories"]) - RULES_ONLY, data["info"])
    except (KeyError, TypeError) as error:
        raise ValueError(f"modello illeggibile: {path}") from error


def read_rooms(path: str | Path, limit: int | None = None) -> list[dict]:
    with open(path, encoding="utf-8") as file:
        rooms = []
        for line in file:
            if limit and len(rooms) >= limit:
                break
            rooms.append(json.loads(line))
    return rooms


def _placements(data: dict) -> tuple[Room, list[Placement]]:
    openings = tuple(Opening(**o) for o in data.get("openings", []))
    room = Room(data["width"], data["depth"], "bedroom", "#ffffff", openings)
    placements = []
    for number, entry in enumerate(data["items"]):
        item = Item(
            str(number), entry["category"], entry["category"],
            entry["width"], entry["depth"], entry["height"], 0, "#ffffff", "dataset",
        )
        x, y, rotation = entry["x"], entry["y"], entry["rotation"]
        wall = None
        if item.category in layout.WALL_CATEGORIES:
            # le posizioni candidate stanno a filo del muro: si allinea anche quella
            # vera, altrimenti il modello imparerebbe a riconoscerla dai centimetri
            rect = Placement(item, x, y, rotation, None).rect
            gap = {0: y, 90: room.width - x - rect.w, 180: room.depth - y - rect.d, 270: x}[rotation]
            if gap <= 15:
                wall = {0: "north", 90: "east", 180: "south", 270: "west"}[rotation]
                x = {90: room.width - rect.w, 270: 0}.get(rotation, x)
                y = {0: 0, 180: room.depth - rect.d}.get(rotation, y)
        placements.append(Placement(item, x, y, rotation, wall))
    return room, placements


def examples(data: dict, rng: random.Random, negatives: int):
    """Per ogni mobile: (categoria, posizione vera, posizioni finte, stanza, già messi)."""
    room, placements = _placements(data)
    for index, real in enumerate(placements):
        others = placements[:index] + placements[index + 1 :]
        # a inizio disposizione ce ne sono pochi, alla fine quasi tutti
        placed = rng.sample(others, rng.randint(0, len(others)))
        partners = [p for p in others if p.item.category in PARTNERS.get(real.item.category, ())]
        if partners and rng.random() < 0.8:
            placed += [p for p in partners if p not in placed]
        boxes = [layout._box(p.rect) for p in placed]
        # le posizioni finte davanti a porte e finestre il layout le scarta comunque
        boxes += [
            layout._box(o.zone(room.width, room.depth))
            for o in room.openings if o.blocks(real.item.height)
        ]
        positions = [
            c for c in layout._candidates(real.item, room)
            if not layout._hits(c[0], c[1], c[4], c[5], boxes)
        ]
        if not positions:
            continue
        fakes = [
            Placement(real.item, x, y, rotation, wall)
            for x, y, rotation, wall, _, _ in rng.sample(positions, min(negatives, len(positions)))
        ]
        yield real.item.category, real, fakes, room, placed


def evaluate(model: Model, rooms: list[dict], seed: int = 1) -> dict:
    """Quanto spesso la posizione vera riceve un voto migliore di una finta.

    0,5 equivale a tirare a caso. Per confronto si misura anche il punteggio a regole.
    """
    rng = random.Random(seed)
    wins: dict[str, list[float]] = {}
    for data in rooms:
        for category, real, fakes, room, placed in examples(data, rng, 10):
            true_score = model.score(real, room, placed)
            rule_placed = [layout._Placed(p, None) for p in placed]
            true_rule = layout._score(real, room, rule_placed, rng)
            for fake in fakes:
                other = model.score(fake, room, placed)
                rule = layout._score(fake, room, rule_placed, rng)
                total = wins.setdefault(category, [0, 0, 0])
                total[0] += 1 if true_score > other else 0.5 if true_score == other else 0
                total[1] += 1 if true_rule < rule else 0.5 if true_rule == rule else 0
                total[2] += 1
    pairs = sum(v[2] for v in wins.values())
    if not pairs:
        raise ValueError("nessun esempio su cui valutare")
    return {
        "pairs": pairs,
        "model": round(sum(v[0] for v in wins.values()) / pairs, 3),
        "rules": round(sum(v[1] for v in wins.values()) / pairs, 3),
        "categories": {
            c: {"model": round(v[0] / v[2], 3), "rules": round(v[1] / v[2], 3), "pairs": v[2]}
            for c, v in sorted(wins.items())
        },
    }


def train(rooms: list[dict], epochs: int = 4, seed: int = 0, negatives: int = 4, log=print) -> Model:
    """Addestra su ~90% delle case e misura sul resto, mai visto."""
    houses = sorted({str(r.get("house", i)) for i, r in enumerate(rooms)})
    rng = random.Random(seed)
    rng.shuffle(houses)
    held = set(houses[: max(1, len(houses) // 10)])
    training = [r for i, r in enumerate(rooms) if str(r.get("house", i)) not in held]
    testing = [r for i, r in enumerate(rooms) if str(r.get("house", i)) in held]
    if not training or not testing:
        raise ValueError("servono stanze di almeno due case diverse")

    network = Network(FEATURES + len(CATEGORIES), seed=seed)
    counts: dict[str, int] = {}
    for epoch in range(epochs):
        rng.shuffle(training)
        loss = samples = 0
        for data in training:
            for category, real, fakes, room, placed in examples(data, rng, negatives):
                if epoch == 0:
                    counts[category] = counts.get(category, 0) + 1
                positive = _inputs(real, room, placed)
                for fake in fakes:
                    # a coppie, così vero e finto pesano allo stesso modo
                    loss += network.learn(positive, 1.0)
                    loss += network.learn(_inputs(fake, room, placed), 0.0)
                    samples += 2
        if not samples:
            raise ValueError("nessun esempio utilizzabile nelle stanze")
        log(f"epoca {epoch + 1}/{epochs}: errore medio {loss / samples:.4f} su {samples} esempi")

    model = Model(network, set(), {})
    result = evaluate(model, testing)
    # una categoria passa al modello solo se ha abbastanza esempi e supera le regole
    model.categories = {
        c for c, n in counts.items()
        if n >= MIN_EXAMPLES and c not in RULES_ONLY and c in result["categories"]
        and result["categories"][c]["model"] > result["categories"][c]["rules"]
    }
    model.info = {
        "training_rooms": len(training),
        "test_rooms": len(testing),
        "examples_per_category": counts,
        "held_out": result,
    }
    return model
