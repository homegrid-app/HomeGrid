"""Conversione dei dati IKEA, senza rete."""

import tempfile
import unittest
from pathlib import Path

from homegrid import api, ikea
from homegrid.catalog import IKEA_PATH, SAMPLE_PATH, CatalogError, LocalCatalog, parse_item
from homegrid.rooms import ROOM_TYPES

SAMPLE = LocalCatalog(SAMPLE_PATH)


def product(**changes):
    base = {
        "itemNo": "00000001", "name": "PROVA", "typeName": "Struttura letto",
        "filterClass": "bed frames", "salesPrice": {"numeral": 99.0},
        "colors": [{"hex": "ffffff"}], "validDesignText": "bianco",
        "pipUrl": "https://example.invalid/p", "mainImageUrl": "javascript:alert(1)",
    }
    return dict(base, **changes)


def info(*measurements):
    return {
        "localisedCommunications": [
            {"languageCode": "en", "measurements": {}},
            {
                "languageCode": "it",
                "measurements": {
                    "detailedMeasurements": [
                        {"type": code, "textMetric": text} for code, text in measurements
                    ]
                },
            },
        ]
    }


BED = info(("00001", "202 cm"), ("00047", "120 cm"), ("00110", "92 cm"))


class ConversionTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(ikea.centimetres("120 cm"), 120)
        self.assertEqual(ikea.centimetres("595 mm"), 59.5)
        self.assertEqual(ikea.centimetres("54,5 cm"), 54.5)
        for text in ("80-120 cm", "1.7 m", "50 kg", None):
            self.assertIsNone(ikea.centimetres(text), text)

    def test_bed(self):
        record = ikea.to_record("bed", product(), BED)
        self.assertEqual((record["width"], record["depth"], record["height"]), (120, 202, 92))
        self.assertEqual(record["color"], "ffffff")
        self.assertFalse(record["color_estimated"])
        item = parse_item(record)
        self.assertEqual(item.color, "#ffffff")
        self.assertIsNone(item.image)  # solo indirizzi https

    def test_table_and_round_table(self):
        long_side = info(("00001", "140 cm"), ("00047", "80 cm"), ("00041", "75 cm"))
        record = ikea.to_record("table", product(), long_side)
        self.assertEqual((record["width"], record["depth"]), (140, 80))
        extendable = info(("00001", "140 cm"), ("00003", "200 cm"), ("00047", "80 cm"), ("00041", "75 cm"))
        self.assertEqual(ikea.to_record("table", product(), extendable)["width"], 200)
        round_one = info(("00042", "60 cm"), ("00041", "45 cm"))
        record = ikea.to_record("coffee_table", product(), round_one)
        self.assertEqual((record["width"], record["depth"]), (60, 60))

    def test_colour_from_description(self):
        record = ikea.to_record("bed", product(colors=[], validDesignText="effetto rovere/bianco"), BED)
        self.assertEqual(record["color"], ikea.COLOUR_WORDS["rovere"])
        self.assertTrue(record["color_estimated"])
        self.assertIsNone(ikea.to_record("bed", product(colors=[], validDesignText="Fantasia"), BED))

    def test_incomplete_products_are_dropped(self):
        self.assertIsNone(ikea.to_record("bed", product(), info(("00047", "120 cm"))))
        self.assertIsNone(ikea.to_record("bed", product(salesPrice={}), BED))
        self.assertIsNone(ikea.to_record("bed", product(), {}))

    def test_filter(self):
        self.assertTrue(ikea.wanted("bed", product()))
        self.assertFalse(ikea.wanted("bed", product(typeName="Struttura letto per bambini")))
        self.assertFalse(ikea.wanted("bed", product(filterClass="mattresses")))

    def test_failed_fetch_keeps_old_catalog(self):
        class Offline:
            def search(self, query, limit):
                raise OSError("rete assente")

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "catalog.json"
            path.write_text("vecchio")
            with self.assertRaises(CatalogError):
                ikea.fetch_catalog(path, Offline(), delay=0, log=lambda *a: None)
            self.assertEqual(path.read_text(), "vecchio")


@unittest.skipUnless(IKEA_PATH.exists(), "catalogo IKEA non scaricato")
class RealCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = LocalCatalog(IKEA_PATH)

    def test_every_category_present(self):
        self.assertEqual(self.catalog.discarded, 0)
        for category in ikea.CATEGORIES:
            self.assertTrue(self.catalog.search(category=category), category)

    def test_rooms_with_real_products(self):
        slowest = missing = 0
        for seed in range(60):
            kind = list(ROOM_TYPES)[seed % len(ROOM_TYPES)]
            request = {"room": {"width": 350 + seed * 3, "depth": 320, "type": kind}, "seed": seed}
            response = api.generate(request, self.catalog)
            boxes = [
                (p["x"], p["y"], p["x"] + p["footprint_width"], p["y"] + p["footprint_depth"])
                for p in response["placements"]
                if p["support"] is None  # ciò che sta su un mobile gli si sovrappone
            ]
            for i, a in enumerate(boxes):
                self.assertTrue(min(a[:2]) >= 0 and a[2] <= request["room"]["width"] + 1e-6 and a[3] <= 320 + 1e-6)
                for b in boxes[i + 1:]:
                    self.assertFalse(
                        min(a[2], b[2]) - max(a[0], b[0]) > 1e-6 and min(a[3], b[3]) - max(a[1], b[1]) > 1e-6
                    )
            placed = {p["item"]["category"] for p in response["placements"]}
            missing += not {c for c, _, required in ROOM_TYPES[kind] if required} <= placed
            slowest = max(slowest, response["elapsed_ms"])
        print(f"\n  IKEA, 60 stanze: la più lenta {slowest} ms, indispensabili mancanti in {missing}")
        self.assertLess(slowest, 5000)
        self.assertLessEqual(missing, 3)


if __name__ == "__main__":
    unittest.main()
