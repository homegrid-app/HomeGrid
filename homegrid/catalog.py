"""Catalogo di mobili letto da un file JSON.

Il file con i prodotti IKEA si crea con `fetch` (vedi ikea.py); se non c'è, si
usa il catalogo di esempio con dati inventati.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from . import colors
from .models import Item

DATA = Path(__file__).resolve().parent.parent / "data"
SAMPLE_PATH = DATA / "catalog.sample.json"
IKEA_PATH = DATA / "catalog.ikea.json"


def default_path() -> Path:
    return IKEA_PATH if IKEA_PATH.exists() else SAMPLE_PATH


class CatalogError(Exception):
    pass


def _number(value, minimum: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < minimum:
        return None
    return value


def _link(value) -> str | None:
    """Solo indirizzi https: finiscono in href e src dell'interfaccia."""
    return value if isinstance(value, str) and value.startswith("https://") else None


def parse_item(raw: dict) -> Item | None:
    """Converte un record in Item. Ritorna None se mancano misure o altri dati."""
    if not isinstance(raw, dict):
        return None
    sizes = [_number(raw.get(key), 1) for key in ("width", "depth", "height")]
    price = _number(raw.get("price"), 0)
    texts = [raw.get(key) for key in ("id", "name", "category")]
    if None in sizes or price is None or not all(isinstance(t, str) and t for t in texts):
        return None
    try:
        color = colors.normalize(raw.get("color", ""))
    except ValueError:
        return None
    return Item(
        *texts,
        *sizes,
        price=price,
        color=color,
        source=str(raw.get("source", "unknown")),
        url=_link(raw.get("url")),
        image=_link(raw.get("image")),
        color_estimated=raw.get("color_estimated") is True,
    )


class Catalog:
    """Interfaccia comune: la logica non sa da dove arrivano i mobili."""

    def all(self) -> list[Item]:
        raise NotImplementedError

    def get(self, item_id: str) -> Item | None:
        return next((item for item in self.all() if item.id == item_id), None)

    def search(self, query: str = "", category: str = "", limit: int = 50) -> list[Item]:
        query = query.strip().lower()
        found = [
            item
            for item in self.all()
            if (not category or item.category == category)
            and (not query or query in item.name.lower() or query in item.category)
        ]
        return found[:limit]


class LocalCatalog(Catalog):
    def __init__(self, path: str | Path | None = None):
        path = path or default_path()
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            records = data["items"]
            self.fetched = data.get("fetched")
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise CatalogError(f"catalogo illeggibile: {path} ({error})") from error
        parsed = [parse_item(record) for record in records]
        self._items = [item for item in parsed if item is not None]
        self.discarded = len(parsed) - len(self._items)

    def all(self) -> list[Item]:
        return list(self._items)

    def adjust(self, change) -> None:
        """Sostituisce i mobili con `change(mobili)`, per esempio con misure corrette."""
        self._items = change(self._items)
