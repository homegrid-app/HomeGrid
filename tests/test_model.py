"""Lettore di ProcTHOR e rete scritta da zero, provati su dati finti."""

import gzip
import json
import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from homegrid import api, procthor
from homegrid import model as brain
from homegrid.catalog import SAMPLE_PATH, LocalCatalog

CATALOG = LocalCatalog(SAMPLE_PATH)


def asset(kind, name, x, y, z):
    return {"assetId": name, "objectType": kind, "boundingBox": {"x": x, "y": y, "z": z}}


ASSETS = [
    asset("Bed", "bed", 1.6, 0.5, 2.0), asset("SideTable", "side", 0.5, 0.6, 0.4),
    asset("Painting", "art", 0.5, 0.5, 0.1),
]


def house(room_type="Bedroom"):
    """Stanza 4 x 3 m: letto contro il muro ovest, comodino a nord, finestra a est."""
    def point(x, z, y=0):
        return {"x": x, "y": y, "z": z}

    def piece(name, number, x, z, turn):
        return {"assetId": name, "id": f"X|{number}|0", "position": point(x, z, 0.3),
                "rotation": {"x": 0, "y": turn, "z": 0}}

    return {
        "rooms": [{"id": "room|2", "roomType": room_type, "floorPolygon": [
            point(1, 2), point(1, 5), point(5, 5), point(5, 2)]}],
        # il muro parte da z = 5: la finestra si misura da lì
        "walls": [{"id": "w", "polygon": [point(5, 5), point(5, 2)]}],
        "windows": [{"room0": "room|2", "room1": "room|2", "wall0": "w",
                     "holePolygon": [point(0.8, 0, 0.9), point(2.0, 0, 2.1)]}],
        "doors": [],
        "objects": [
            piece("bed", 2, 2.0, 3.5, 90), piece("side", 2, 3.0, 2.2, 0),
            piece("art", 2, 3.0, 3.0, 0), piece("side", 7, 3.0, 3.0, 0),
        ],
    }


def toy_rooms(count):
    """Regola semplice da imparare: letto in alto al centro del muro nord, armadio a ovest in fondo."""
    rooms = []
    for number in range(count):
        rng = random.Random(number)
        width, depth = rng.randint(350, 500), rng.randint(350, 500)
        rooms.append({"house": str(number), "width": width, "depth": depth, "openings": [], "items": [
            {"category": "bed", "width": 160, "depth": 200, "height": 50,
             "x": (width - 160) / 2, "y": 0, "rotation": 0},
            {"category": "wardrobe", "width": 100, "depth": 60, "height": 200,
             "x": 0, "y": depth - 100, "rotation": 270},
        ]})
    return rooms


class ProcthorTest(unittest.TestCase):
    ASSETS = {a["assetId"]: a for a in ASSETS}

    def test_convert_house(self):
        stats = Counter()
        (room,) = procthor.convert_house(house(), self.ASSETS, stats, "prova")
        self.assertEqual((room["width"], room["depth"]), (400, 300))
        bed, nightstand = room["items"]
        # rotazione 90: il fronte guarda a est, quindi il retro è a ovest
        self.assertEqual((bed["rotation"], bed["x"], bed["y"]), (270, 0, 70))
        self.assertEqual((nightstand["category"], nightstand["x"], nightstand["y"]),
                         ("nightstand", 175, 0))
        self.assertEqual(room["openings"], [
            {"kind": "window", "wall": "east", "offset": 100, "width": 120, "sill": 90, "height": 120}
        ])
        self.assertEqual(stats["bed: retro al muro"], 1)

    def test_side_table_is_nightstand_only_in_bedroom(self):
        self.assertEqual(list(procthor.convert_house(
            house("LivingRoom"), self.ASSETS, Counter())), [])

    def test_prepare(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with gzip.open(folder / "houses.jsonl.gz", "wt") as file:
                file.write(json.dumps(house()) + "\n{\n")
            (folder / "assets.json").write_text(json.dumps({"tutti": ASSETS}))
            out = folder / "rooms.jsonl"
            count = procthor.prepare(
                folder / "houses.jsonl.gz", folder / "assets.json", out, log=lambda *a: None)
            self.assertEqual(count, 1)
            self.assertEqual(brain.read_rooms(out)[0]["house"], "0")


class NetworkTest(unittest.TestCase):
    def test_learns_xor(self):
        network = brain.Network(2, hidden=8, seed=1)
        data = [([0, 0], 0), ([0, 1], 1), ([1, 0], 1), ([1, 1], 0)]
        for _ in range(600):
            for x, target in data:
                network.learn(x, target, rate=0.02)
        for x, target in data:
            self.assertAlmostEqual(network.predict(x), target, delta=0.1)


class TrainingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = brain.train(toy_rooms(300), epochs=3, log=lambda *a: None)

    def test_beats_chance_on_unseen_rooms(self):
        result = self.model.info["held_out"]
        print(f"\n  dati finti: modello {result['model']}, regole {result['rules']}")
        self.assertGreater(result["model"], 0.85)
        self.assertEqual(self.model.categories, {"bed", "wardrobe"})

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            self.assertIsNone(brain.load(path))
            self.model.save(path)
            again = brain.load(path)
            self.assertEqual(again.network.first, self.model.network.first)
            path.write_text("{}")
            with self.assertRaises(ValueError):
                brain.load(path)

    def test_model_guides_layout_and_stays_valid(self):
        centred = {True: 0, False: 0}
        for seed in range(30):
            for use in (True, False):
                response = api.generate({
                    "room": {"width": 420, "depth": 420, "type": "bedroom"}, "seed": seed,
                    "items": [{"id": "sample-bed-2"}, {"id": "sample-wardrobe-1"}],
                    "use_model": use,
                }, CATALOG, self.model)
                self.assertEqual(response["model"]["used"], use)
                self.assertEqual(len(response["placements"]), 2)
                for p in response["placements"]:
                    if p["item"]["category"] == "bed":
                        centred[use] += abs(p["x"] + p["footprint_width"] / 2 - 210) <= 40 or \
                            abs(p["y"] + p["footprint_depth"] / 2 - 210) <= 40
        print(f"  letto centrato sul muro: {centred[True]}/30 col modello, {centred[False]}/30 senza")
        self.assertGreater(centred[True], centred[False])

    def test_same_seed_same_layout(self):
        request = {"room": {"width": 400, "depth": 350, "type": "bedroom"}, "seed": 3}
        first = api.generate(request, CATALOG, self.model)
        second = api.generate(request, CATALOG, self.model)
        self.assertEqual(first["placements"], second["placements"])

    def test_speed_with_model(self):
        self.model.categories = set(brain.CATEGORIES)
        try:
            for side in (300, 2000):
                response = api.generate({
                    "room": {"width": side, "depth": side, "type": "kitchen"}, "seed": 1,
                    "items": [{"category": c, "quantity": 10} for c in ("coffee_table", "table", "chair")],
                }, CATALOG, self.model)
                print(f"  30 mobili col modello, stanza {side}: {response['elapsed_ms']} ms")
                self.assertLess(response["elapsed_ms"], 5000)
        finally:
            self.model.categories = {"bed", "wardrobe"}


if __name__ == "__main__":
    unittest.main()
