import json
import random
import json
import struct
import tempfile
from collections import Counter
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from homegrid import api, colors, decor, layout, models3d, rooms
from homegrid.catalog import SAMPLE_PATH, LocalCatalog, parse_item
from homegrid.models import Item, Opening, Placement, Rect, Room
from homegrid.server import make_server

CATALOG = LocalCatalog(SAMPLE_PATH)


def request(**extra):
    base = {"room": {"width": 400, "depth": 350, "type": "bedroom"}, "seed": 1}
    base.update(extra)
    return base


def random_request(number):
    rng = random.Random(number)
    return {
        "room": {
            "width": rng.randint(150, 700),
            "depth": rng.randint(150, 700),
            "type": rng.choice(list(rooms.ROOM_TYPES)),
            "wall_color": f"#{rng.randrange(0x1000000):06x}",
        },
        "seed": number,
    }


class LayoutTest(unittest.TestCase):
    def check(self, response):
        """Controllo scritto a parte, senza usare layout.validate."""
        room = response["room"]
        every = response["placements"]
        for p in every:  # ciò che è appoggiato sta dentro il piano del mobile
            if p["support"] is not None:
                base = every[p["support"]]
                self.assertIsNone(base["support"])
                self.assertEqual(p["elevation"], base["item"]["height"])
                for axis, size in (("x", "footprint_width"), ("y", "footprint_depth")):
                    self.assertGreaterEqual(p[axis], base[axis] - 1e-6)
                    self.assertLessEqual(p[axis] + p[size], base[axis] + base[size] + 1e-6)
        boxes = [
            (p["x"], p["y"], p["x"] + p["footprint_width"], p["y"] + p["footprint_depth"])
            for p in every
            if p["support"] is None
        ]
        for i, (x1, y1, x2, y2) in enumerate(boxes):
            self.assertGreaterEqual(min(x1, y1), 0)
            self.assertLessEqual(x2, room["width"] + 1e-6)
            self.assertLessEqual(y2, room["depth"] + 1e-6)
            for a1, b1, a2, b2 in boxes[i + 1 :]:
                overlap = min(x2, a2) - max(x1, a1) > 1e-6 and min(y2, b2) - max(y1, b1) > 1e-6
                self.assertFalse(overlap, f"sovrapposizione, seme {response['seed']}")

    def test_kpi_random_rooms_valid_and_fast(self):
        slowest = 0
        for number in range(100):
            response = api.generate(random_request(number), CATALOG)
            self.check(response)
            slowest = max(slowest, response["elapsed_ms"])
        self.assertLess(slowest, 5000)
        print(f"\n  100 stanze casuali, la più lenta: {slowest} ms")

    def test_kpi_worst_case_fast(self):
        items = [{"category": "coffee_table", "quantity": 10},
                 {"category": "table", "quantity": 10},
                 {"category": "chair", "quantity": 10}]
        for side in (300, 2000):
            room = {"width": side, "depth": side, "type": "kitchen"}
            response = api.generate(request(room=room, items=items), CATALOG)
            self.check(response)
            print(f"\n  30 mobili, stanza {side} cm: {response['elapsed_ms']} ms")
            self.assertLess(response["elapsed_ms"], 5000)

    def test_normal_bedroom_places_required_items(self):
        for seed in range(20):
            response = api.generate(request(seed=seed), CATALOG)
            placed = {p["item"]["category"] for p in response["placements"]}
            self.assertTrue({"bed", "wardrobe"} <= placed, f"seme {seed}")

    def test_chairs_sit_next_to_the_table(self):
        room = {"width": 450, "depth": 450, "type": "kitchen"}
        items = [{"id": "sample-table-1"}, {"id": "sample-chair-1", "quantity": 4}]
        for seed in range(10):
            response = api.generate(request(room=room, items=items, seed=seed), CATALOG)
            table, *chairs = response["placements"]
            self.assertEqual(len(chairs), 4)
            for chair in chairs:
                gap_x, gap_y = (
                    max(table[axis] - chair[axis] - chair[size],
                        chair[axis] - table[axis] - table[size])
                    for axis, size in (("x", "footprint_width"), ("y", "footprint_depth"))
                )
                self.assertAlmostEqual(max(gap_x, gap_y), 0, msg=f"seme {seed}")

    def test_wall_items_touch_their_wall(self):
        response = api.generate(request(), CATALOG)
        for p in response["placements"]:
            if p["wall"] == "north":
                self.assertEqual(p["y"], 0)
            elif p["wall"] == "south":
                self.assertEqual(p["y"] + p["footprint_depth"], 350)
            elif p["wall"] == "west":
                self.assertEqual(p["x"], 0)
            elif p["wall"] == "east":
                self.assertEqual(p["x"] + p["footprint_width"], 400)

    def test_same_seed_same_layout_and_seeds_differ(self):
        def run(seed):
            response = api.generate(request(seed=seed), CATALOG)
            del response["elapsed_ms"]
            return json.dumps(response, sort_keys=True)

        self.assertEqual(run(7), run(7))
        self.assertGreater(len({run(seed) for seed in range(5)}), 1)

    def test_item_too_big_is_unplaced(self):
        response = api.generate(
            request(room={"width": 120, "depth": 120, "type": "bedroom"},
                    items=[{"id": "sample-bed-2"}]),
            CATALOG,
        )
        self.assertEqual(response["placements"], [])
        self.assertEqual(len(response["unplaced"]), 1)

    def test_validate_detects_errors(self):
        item = CATALOG.get("sample-desk-1")
        room = Room(300, 300, "study", "#ffffff")
        overlapping = [Placement(item, 0, 0, 0, None), Placement(item, 10, 10, 0, None)]
        self.assertEqual(len(layout.validate(room, overlapping)), 1)
        outside = [Placement(item, 250, 0, 0, None)]
        self.assertEqual(len(layout.validate(room, outside)), 1)


DOOR = {"type": "door", "wall": "south", "offset": 20, "width": 90}
WINDOW = {"type": "window", "wall": "north", "offset": 100, "width": 150, "sill": 90}


class OpeningTest(unittest.TestCase):
    def test_zones(self):
        door = Opening("door", "east", 10, 80, 0, 210)
        self.assertEqual(door.zone(400, 300), Rect(320, 10, 80, 80))
        window = Opening("window", "south", 50, 100, 90, 120)
        self.assertEqual(window.zone(400, 300), Rect(50, 290, 100, 10))
        self.assertTrue(window.blocks(91))
        self.assertFalse(window.blocks(90))

    def test_validate_door_and_window(self):
        room = Room(400, 300, "study", "#ffffff", (
            Opening("door", "south", 0, 90, 0, 210),
            Opening("window", "north", 0, 200, 90, 120),
        ))
        desk = CATALOG.get("sample-desk-1")  # alta 75: sta sotto la finestra
        wardrobe = CATALOG.get("sample-wardrobe-1")  # alta 200: la coprirebbe
        self.assertEqual(layout.validate(room, [Placement(desk, 0, 0, 0, "north")]), [])
        self.assertEqual(len(layout.validate(room, [Placement(wardrobe, 0, 0, 0, "north")])), 1)
        self.assertEqual(len(layout.validate(room, [Placement(desk, 0, 240, 180, "south")])), 1)

    def test_random_rooms_keep_openings_free(self):
        placed = 0
        for number in range(120):
            data = random_request(number)
            rng = random.Random(number)
            openings = []
            for wall in rng.sample(["north", "east", "south", "west"], rng.randint(1, 3)):
                length = data["room"]["width" if wall in ("north", "south") else "depth"]
                width = rng.randint(60, 130)
                openings.append({
                    "type": rng.choice(["door", "window"]), "wall": wall,
                    "offset": rng.randint(0, length - width), "width": width,
                })
            data["room"]["openings"] = openings
            response = api.generate(data, CATALOG)
            room = response["room"]
            for p in response["placements"]:
                placed += 1
                body = Rect(p["x"], p["y"], p["footprint_width"], p["footprint_depth"])
                for o in room["openings"]:
                    opening = Opening(**o)
                    if opening.blocks(p["item"]["height"]):
                        self.assertFalse(
                            body.overlaps(opening.zone(room["width"], room["depth"])), number
                        )
        self.assertGreater(placed, 200)

    def test_bedroom_with_openings_still_furnished(self):
        room = dict(request()["room"], openings=[DOOR, WINDOW])
        for seed in range(20):
            response = api.generate(request(room=room, seed=seed), CATALOG)
            categories = {p["item"]["category"] for p in response["placements"]}
            self.assertTrue({"bed", "wardrobe"} <= categories, f"seme {seed}")

    def test_bad_openings(self):
        base = request()["room"]
        for openings in (
            "porta", [3], [dict(DOOR, type="arco")], [dict(DOOR, wall="up")],
            [dict(DOOR, offset=390)], [dict(DOOR, offset=-1)], [dict(DOOR, width="90")],
            [{"type": "door", "wall": "north"}], [DOOR, dict(DOOR, offset=60)], [DOOR] * 13,
        ):
            with self.assertRaises(api.RequestError, msg=repr(openings)):
                api.generate(request(room=dict(base, openings=openings)), CATALOG)


class BudgetTest(unittest.TestCase):
    def test_automatic_choice_respects_limits(self):
        for seed in range(30):
            response = api.generate(
                request(seed=seed, budget={"total": 400, "per_item": 200}), CATALOG
            )
            self.assertTrue(response["budget"]["ok"], response["budget"])

    def test_zero_budget_places_nothing(self):
        response = api.generate(request(budget={"total": 0}), CATALOG)
        self.assertEqual(response["placements"], [])
        self.assertTrue(response["skipped"])

    def test_user_choice_over_budget_is_reported(self):
        response = api.generate(
            request(items=[{"id": "sample-bed-2"}], budget={"total": 100, "per_item": 100}),
            CATALOG,
        )
        self.assertFalse(response["budget"]["ok"])
        self.assertTrue(response["budget"]["over_total"])
        self.assertEqual(len(response["budget"]["over_items"]), 1)


class ColorTest(unittest.TestCase):
    def test_known_contrast_values(self):
        self.assertAlmostEqual(colors.contrast("#000000", "#ffffff"), 21)
        self.assertAlmostEqual(colors.contrast("#123456", "#123456"), 1)
        self.assertAlmostEqual(colors.contrast("#767676", "#ffffff"), 4.54, places=2)

    def test_text_color_always_readable(self):
        for value in range(0, 0x1000000, 0x030507):
            background = f"#{value:06x}"
            self.assertGreaterEqual(
                colors.contrast(colors.text_color(background), background), 4.5
            )

    def test_palette_and_invalid_color(self):
        self.assertEqual(colors.palette("#ff0000")["complementary"], ["#00ffff"])
        with self.assertRaises(ValueError):
            colors.normalize("rosso")


class CatalogTest(unittest.TestCase):
    def test_sample_catalog(self):
        self.assertEqual(CATALOG.discarded, 0)
        self.assertEqual(len({i.id for i in CATALOG.all()}), len(CATALOG.all()))
        self.assertTrue(all(i.source == "sample" for i in CATALOG.all()))
        for wanted in rooms.ROOM_TYPES.values():
            for category, _, _ in wanted:
                self.assertTrue(CATALOG.search(category=category), category)

    def test_items_without_measures_are_discarded(self):
        good = CATALOG.all()[0].to_dict()
        self.assertIsInstance(parse_item(good), Item)
        for key in ("width", "depth", "height", "price", "color", "name"):
            broken = dict(good)
            del broken[key]
            self.assertIsNone(parse_item(broken), key)
        self.assertIsNone(parse_item(dict(good, width=0)))
        self.assertIsNone(parse_item(dict(good, width=float("nan"))))


class RequestTest(unittest.TestCase):
    def test_bad_requests(self):
        good_room = request()["room"]
        bad = [
            None,
            {},
            request(room=dict(good_room, width=-1)),
            request(room=dict(good_room, width="400")),
            request(room=dict(good_room, width=float("nan"))),
            request(room=dict(good_room, type=["bedroom"])),
            request(room=dict(good_room, wall_color=5)),
            request(items=[{"id": "non-esiste"}]),
            request(items=[{"category": "tappeto"}]),
            request(items=[{"category": "bed", "quantity": 1000}]),
            request(items=[{}]),
            request(items="bed"),
            request(budget={"total": -5}),
            request(budget=3),
            request(seed="abc"),
        ]
        for value in bad:
            with self.assertRaises(api.RequestError, msg=repr(value)):
                api.generate(value, CATALOG)

    def test_any_category_can_be_added_to_any_room(self):
        categories = sorted({item.category for item in CATALOG.all()})
        for room_type, defaults in rooms.ROOM_TYPES.items():
            usual = [{"category": c, "quantity": q} for c, q, _ in defaults]
            present = {c for c, _, _ in defaults}
            for extra in categories:
                if extra in present:
                    continue
                for seed in range(3):
                    # solleva un errore se il layout non è valido
                    api.generate(
                        {
                            "room": {"width": 400, "depth": 350, "type": room_type},
                            "items": usual + [{"category": extra}],
                            "seed": seed,
                        },
                        CATALOG,
                    )

    def test_floor_lamp_added_to_a_bedroom_is_placed(self):
        response = api.generate(
            request(items=[{"category": "bed"}, {"category": "floor_lamp"}]), CATALOG
        )
        placed = [p["item"]["category"] for p in response["placements"]]
        self.assertIn("floor_lamp", placed)

    def test_missing_seed_is_returned(self):
        response = api.generate({"room": request()["room"]}, CATALOG)
        self.assertIsInstance(response["seed"], int)


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(CATALOG, port=0)
        cls.server.RequestHandlerClass.log_message = lambda *args: None
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, body: bytes, headers=None):
        return urlopen(Request(self.url + "/api/generate", body, headers or {}), timeout=10)

    def test_endpoints(self):
        with urlopen(self.url + "/api/catalog?category=bed", timeout=10) as response:
            self.assertEqual(len(json.load(response)["items"]), 3)
        with urlopen(self.url + "/api/info", timeout=10) as response:
            self.assertIn("floor_lamp", json.load(response)["categories"])
        with urlopen(self.url + "/api/room-types", timeout=10) as response:
            self.assertIn("kitchen", json.load(response))
        with self.post(json.dumps(request()).encode()) as response:
            self.assertTrue(json.load(response)["placements"])

    def test_errors(self):
        for body in (b"{", b"[]", b'{"room": 1}'):
            with self.assertRaises(HTTPError) as caught:
                self.post(body)
            self.assertEqual(caught.exception.code, 400)
            caught.exception.close()

    def test_cors_only_local(self):
        body = json.dumps(request()).encode()
        with self.post(body, {"Origin": "http://localhost:5173"}) as response:
            self.assertEqual(
                response.headers["Access-Control-Allow-Origin"], "http://localhost:5173"
            )
        with self.post(body, {"Origin": "https://example.com"}) as response:
            self.assertIsNone(response.headers["Access-Control-Allow-Origin"])


class PaletteTest(unittest.TestCase):
    def test_distance(self):
        self.assertAlmostEqual(colors.palette_distance("#721c1c", ("#ffffff", "#721c1c")), 0)
        self.assertAlmostEqual(colors.palette_distance("#000000", ("#ffffff",)), 100, delta=0.1)

    def test_choice_follows_palette(self):
        room = {"width": 450, "depth": 400, "type": "living_room"}
        catalog = LocalCatalog(SAMPLE_PATH)
        average = {}
        for wanted in ("#222222", "#ffffff"):
            total = count = 0
            for seed in range(20):
                response = api.generate({"room": room, "seed": seed, "palette": [wanted]}, catalog)
                self.assertEqual(response["colors"]["chosen"], [wanted])
                for p in response["placements"]:
                    total += colors.luminance(p["item"]["color"])
                    count += 1
            average[wanted] = total / count
        self.assertLess(average["#222222"], average["#ffffff"])

    def test_report_and_bad_palette(self):
        catalog = LocalCatalog(SAMPLE_PATH)
        request = {"room": {"width": 450, "depth": 400, "type": "bedroom"}, "seed": 1}
        response = api.generate(request, catalog)
        self.assertEqual(response["colors"]["chosen"], [])
        self.assertTrue(all(c["in_palette"] is None for c in response["colors"]["items"]))
        for bad in ("#fff000", ["rosso"], ["#000000"] * 7, [5]):
            with self.assertRaises(api.RequestError, msg=repr(bad)):
                api.generate({**request, "palette": bad}, catalog)


def touching(a, b):
    return (a.x <= b.x + b.w + 1 and b.x <= a.x + a.w + 1
            and a.y <= b.y + b.d + 1 and b.y <= a.y + a.d + 1)


class KitchenAndChairTest(unittest.TestCase):
    def rects(self, response, category):
        return [
            (Rect(p["x"], p["y"], p["footprint_width"], p["footprint_depth"]), p)
            for p in response["placements"] if p["item"]["category"] == category
        ]

    def test_kitchen_is_one_run_of_four_units_and_fridge(self):
        for seed in range(20):
            room = {"width": 450, "depth": 400, "type": "kitchen"}
            response = api.generate(request(room=room, seed=seed), CATALOG)
            units = self.rects(response, "kitchen_unit")
            self.assertEqual(len(units), 4, f"seme {seed}")
            pieces = [
                Placement(CATALOG.get(p["item"]["id"]), p["x"], p["y"], p["rotation"], p["wall"])
                for _, p in units + self.rects(response, "fridge")
            ]
            self.assertEqual(layout._breaks(pieces), 0, f"seme {seed}")

    def test_breaks_counts_separate_groups(self):
        unit = next(i for i in CATALOG.all() if i.category == "kitchen_unit")
        first = Placement(unit, 0, 0, 0, "north")
        beside = Placement(unit, unit.width, 0, 0, "north")
        away = Placement(unit, unit.width * 2 + 50, 0, 0, "north")
        self.assertEqual(layout._breaks([first, beside]), 0)
        self.assertEqual(layout._breaks([first, beside, away]), 1)

    def test_automatic_units_are_modules_with_one_sink(self):
        def unit(code, name, width):
            return Item(code, name, "kitchen_unit", width, 60, 88, 50, "#ffffff", "sample")

        catalog = [
            unit("a", "Base", 60), unit("b", "Base per lavello", 60),
            unit("c", "Base angolare", 60), unit("d", "Base", 20),
        ]
        room = Room(400, 400, "kitchen", "#ffffff")
        for seed in range(10):
            chosen, _ = rooms.choose_items(
                room, [("kitchen_unit", 4, True)], catalog, random.Random(seed)
            )
            self.assertEqual([i.id for i in chosen], ["b", "a", "a", "a"])

    def test_every_chair_touches_a_table_and_faces_it(self):
        front = {0: (0, 1), 90: (-1, 0), 180: (0, -1), 270: (1, 0)}
        for seed in range(40):
            rng = random.Random(seed)
            room = {"width": rng.randint(250, 550), "depth": rng.randint(250, 550), "type": "kitchen"}
            response = api.generate(request(room=room, seed=seed), CATALOG)
            tables = self.rects(response, "table")
            for chair, data in self.rects(response, "chair"):
                fx, fy = front[data["rotation"]]
                self.assertTrue(any(
                    touching(chair, table)
                    and (table.x + table.w / 2 - chair.x - chair.w / 2) * fx
                    + (table.y + table.d / 2 - chair.y - chair.d / 2) * fy > 0
                    for table, _ in tables
                ), f"seme {seed}")

    def test_chairs_without_room_at_the_table_stay_out(self):
        items = [{"id": "sample-table-1"}, {"id": "sample-chair-1", "quantity": 10}]
        room = {"width": 500, "depth": 500, "type": "kitchen"}
        response = api.generate(request(room=room, items=items), CATALOG)
        self.assertTrue(response["unplaced"])
        table = self.rects(response, "table")[0][0]
        for chair, _ in self.rects(response, "chair"):
            self.assertTrue(touching(chair, table))


class Models3dTest(unittest.TestCase):
    def test_model_larger_than_catalog_enlarges_item(self):
        wanted = CATALOG.all()[0]
        # un solo pezzo, in metri: 20 cm più largo del catalogo, ruotato dal nodo
        high = [(wanted.depth) / 100, 0.5, (wanted.width + 20) / 100]
        data = json.dumps({
            "scenes": [{"nodes": [0]}],
            "nodes": [{"mesh": 0, "rotation": [0, 0.7071068, 0, 0.7071068]}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "accessors": [{"min": [0, 0, 0], "max": high}],
        }).encode()
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "m.glb"
            path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 20 + len(data), len(data), b"JSON") + data)
            across, tall, deep = models3d.bounds(path)
            self.assertAlmostEqual(across, wanted.width + 20, places=2)
            self.assertAlmostEqual(deep, wanted.depth, places=2)
            item = models3d.real_sizes([wanted], {wanted.id: path})[0]
            self.assertTrue(item.from_model)
            self.assertIn(item.width, (wanted.width + 20, wanted.width + 21))
            self.assertEqual(item.depth, wanted.depth)
            path.write_bytes(b"rotto")
            self.assertEqual(models3d.real_sizes([wanted], {wanted.id: path}), [wanted])

    def entry(self, url, market="IT", kind="glb"):
        return {"url": url, "markets": [market], "format": kind}

    def test_url_choice(self):
        base = "https://web-api.ikea.com/dimma/assets/"
        data = {"models": [
            self.entry("https://example.com/a.glb"),
            self.entry(base + "geomagical/b.glb"),
            self.entry(base + "c.glb", market="US"),
            self.entry(base + "d.usdz", kind="usdz"),
            self.entry(base + "e.glb", kind="glb_draco"),
            self.entry(base + "f.glb"),
        ]}
        self.assertEqual(models3d.choose_url(data), base + "f.glb")
        self.assertIsNone(models3d.choose_url({"models": data["models"][:4]}))

    def test_urls_from_the_product_page(self):
        base = "https://web-api.ikea.com/dimma/assets/"
        good = base + "1.2/12345678/x/rqp3/glb_draco/a.glb"
        plain = base + "1.2/12345678/x/rqp3/glb/a.glb"
        low = base + "1.2/12345678/x/rqp1/glb_draco/a.glb"
        simple = base + "geomagical/12345678/x/simple/glb/b-simple+draco.glb"
        other = base + "1.2/99999999/x/rqp3/glb/c.glb"
        page = " ".join(f'"{u}"' for u in (simple, low, other, plain))
        page += ' "' + good.replace("/", "\\/") + '" "https://example.com/12345678/d.glb"'
        self.assertEqual(models3d.page_urls(page, "12345678"), [good, plain, low, simple])

    def test_manifest_cannot_leave_the_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "models"
            folder.mkdir()
            (folder / "ok.glb").write_bytes(b"glTF")
            (Path(temporary) / "secret").write_bytes(b"x")
            (folder / "manifest.json").write_text(
                json.dumps({"a": "ok.glb", "b": "../secret", "c": "missing.glb"})
            )
            self.assertEqual(list(models3d.available(folder)), ["a"])

    def test_preference_and_model_address(self):
        wanted = [i for i in CATALOG.all() if i.category == "bed"][-1]
        body = request(prefer_models=True, items=[{"category": "bed"}])
        response = api.generate(body, CATALOG, models3d={wanted.id: None})
        piece = response["placements"][0]
        self.assertEqual(piece["item"]["id"], wanted.id)
        self.assertEqual(piece["model"], f"/models/{wanted.id}.glb")

    def test_server_serves_only_listed_models(self):
        with tempfile.TemporaryDirectory() as temporary:
            mesh = Path(temporary) / "x.glb"
            mesh.write_bytes(b"glTF-prova")
            server = make_server(CATALOG, port=0, models3d={"x": mesh})
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/models/x.glb") as response:
                    self.assertEqual(response.headers["Content-Type"], "model/gltf-binary")
                    self.assertEqual(response.read(), b"glTF-prova")
                for path in ("/models/y.glb", "/models/../x.glb", "/vendor/three/altro.js"):
                    with self.assertRaises(HTTPError) as caught:
                        urlopen(base + path)
                    caught.exception.close()
                with urlopen(base + "/vendor/three/build/three.module.min.js") as response:
                    self.assertEqual(response.status, 200)
                    response.read()
            finally:
                server.shutdown()
                server.server_close()


class DecorTest(unittest.TestCase):
    def rooms(self):
        for number, kind in enumerate(list(rooms.ROOM_TYPES) * 15):
            yield {
                "room": {
                    "width": 300 + number * 4, "depth": 340, "type": kind,
                    "openings": [{"type": "door", "wall": "south", "offset": 20}],
                },
                "seed": number,
            }

    def test_furniture_is_the_same_with_and_without_decor(self):
        for body in self.rooms():
            kind = body["room"]["type"]
            plain = [
                {"category": c, "quantity": q}
                for c, q, _ in rooms.ROOM_TYPES[kind]
                if c not in decor.CATEGORIES
            ]
            full = api.generate(body, CATALOG)
            bare = api.generate({**body, "items": plain}, CATALOG)
            furniture = [
                p for p in full["placements"] if p["item"]["category"] not in decor.CATEGORIES
            ]
            self.assertEqual(furniture, bare["placements"], body["seed"])
            self.assertEqual(full["placements"][: len(furniture)], furniture)

    def test_lamps_and_plants_are_placed_where_they_make_sense(self):
        counts = Counter()
        for body in self.rooms():
            response = api.generate(body, CATALOG)
            door = Rect(20, 340 - 90, 90, 90)
            for p in response["placements"]:
                category = p["item"]["category"]
                if category not in decor.CATEGORIES:
                    continue
                counts[category] += 1
                if category in decor.SURFACE:
                    base = response["placements"][p["support"]]["item"]["category"]
                    self.assertIn(base, decor.SUPPORTS[category])
                else:
                    self.assertIsNone(p["support"])
                    self.assertIsNotNone(p["wall"])
                    self.assertFalse(door.overlaps(
                        Rect(p["x"], p["y"], p["footprint_width"], p["footprint_depth"])
                    ))
        for category in decor.CATEGORIES:
            self.assertGreater(counts[category], 5, category)

    def test_lamp_without_a_table_is_left_out(self):
        body = {
            "room": {"width": 400, "depth": 350, "type": "bedroom"},
            "items": [{"category": "table_lamp"}],
        }
        response = api.generate(body, CATALOG)
        self.assertEqual(response["placements"], [])
        self.assertEqual(len(response["unplaced"]), 1)


if __name__ == "__main__":
    unittest.main()
