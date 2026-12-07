"""Scarica prodotti veri da IKEA Italia e li salva in un catalogo locale.

Usa vrslev/ikea-api-client (archiviato nel 2024), con due chiamate:
- Search     -> nome, tipo, prezzo, colori, immagine, link
- IngkaItems -> misure

Il programma lavora poi solo sul file salvato: la demo non dipende dal servizio
e le richieste a IKEA restano poche. Solo per uso didattico.
"""

from __future__ import annotations

import json
import re
import time
import warnings
from datetime import date
from pathlib import Path

from .catalog import CatalogError, parse_item

# categoria -> (ricerca, filterClass ammessa, inizio del tipo di prodotto)
CATEGORIES: dict[str, tuple[str, str, str]] = {
    "bed": ("struttura letto", "bed frames", "struttura letto"),
    "wardrobe": ("guardaroba", "wardrobes", "guardaroba"),
    "nightstand": ("comodino", "", "comodino"),
    "dresser": ("cassettiera", "chest of drawers", "cassettiera"),
    "desk": ("scrivania", "desks", "scrivania"),
    "chair": ("sedia", "chairs", "sedia"),
    "sofa": ("divano", "sofas", "divano"),
    "armchair": ("poltrona", "armchairs", "poltrona"),
    "tv_unit": ("mobile tv", "media furniture", "mobile tv"),
    "coffee_table": ("tavolino", "side tables", "tavolino"),
    "bookcase": ("libreria", "bookcases and display cabinets", "libreria"),
    "kitchen_unit": ("mobile base cucina", "base cabinets", "mobile base"),
    "fridge": ("frigorifero", "fridges and freezers", "frigorifero"),
    "table": ("tavolo", "tables", "tavolo"),
    "floor_lamp": ("lampada da terra", "floor lamps", "lampada da terra"),
    "table_lamp": ("lampada da tavolo", "table and work lamps", "lampada da tavolo"),
    "plant": ("pianta artificiale", "artificial plants", "pianta artificiale in vaso"),
    "small_plant": (
        "pianta artificiale piccola", "artificial plants", "pianta artificiale in vaso"
    ),
}
LAMPS = {"floor_lamp", "table_lamp"}
PLANTS = {"plant", "small_plant"}
SMALL_PLANT, TALL_PLANT = 45, 60  # cm: altezza massima della piantina, minima della pianta
# prodotti che il tipo non basta a escludere
EXCLUDE = ("bambin", "bar", "da esterno", "da giardino", "divano letto angolare")
# lampade che non stanno in piedi per terra o su un mobile
EXCLUDE_LAMPS = ("ad arco", "terra/parete", "tavolo/parete")

# IKEA non sempre indica il colore in esadecimale: in quel caso si stima dalla
# descrizione ("bianco", "effetto rovere"...). Vale la prima parola riconosciuta.
COLOUR_WORDS = {
    "bianco": "#ffffff", "bianca": "#ffffff", "nero": "#1f1f1f", "nera": "#1f1f1f",
    "marrone-nero": "#2b211d", "antracite": "#3a3d40", "grigio": "#8c8c8c",
    "grigia": "#8c8c8c", "beige": "#e3d3b5", "ecru": "#eee6d3", "marrone": "#6b4a32",
    "mordente": "#6b4a32", "rovere": "#b98b5e", "frassino": "#c9a97e",
    "betulla": "#d9bd8b", "faggio": "#caa171", "pino": "#d6b07a", "bambù": "#caa76a",
    "noce": "#5c3d2a", "blu": "#2f4a6d", "azzurro": "#8fb8d8", "turchese": "#3f9c9a",
    "verde": "#5f7a55", "rosso": "#a63a2f", "giallo": "#e3b93c", "rosa": "#e0a9a6",
    "arancione": "#d9772f", "inox": "#b8bcc0", "alluminio": "#b8bcc0",
}

# codici delle misure nelle risposte di IngkaItems
LENGTH, MAX_LENGTH, HEIGHT, DIAMETER = "00001", "00003", "00041", "00042"
DEPTH, WIDTH, HEADBOARD = "00044", "00047", "00110"
MAX_WIDTH, MAX_DEPTH, BACK_HEIGHT = "00046", "00081", "00414"
BASE, SHADE, POT, PLANT_HEIGHT = "00028", "00027", "00189", "00190"
_LENGTH_TEXT = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)\s*$")


def centimetres(text) -> float | None:
    """'120 cm' o '1200 mm' -> 120. Intervalli e altre unità vengono rifiutati."""
    match = _LENGTH_TEXT.match(text) if isinstance(text, str) else None
    if not match:
        return None
    value = float(match.group(1).replace(",", "."))
    if match.group(2) == "mm":
        value /= 10
    return int(value) if value.is_integer() else value


def measures(info: dict, language: str = "it") -> dict[str, float]:
    """Estrae {codice misura: cm} da un elemento della risposta di IngkaItems."""
    for communication in info.get("localisedCommunications", []):
        if communication.get("languageCode") != language:
            continue
        found = {}
        for entry in communication.get("measurements", {}).get("detailedMeasurements", []):
            value = centimetres(entry.get("textMetric"))
            if value is not None:
                found.setdefault(entry.get("type"), value)
        return found
    return {}


def sizes(category: str, m: dict[str, float]) -> tuple | None:
    """(larghezza, profondità, altezza) secondo la convenzione di Item."""
    if category in LAMPS:
        # l'ingombro è il cerchio più largo tra base e paralume
        across = max((m.get(code, 0) for code in (BASE, SHADE, DIAMETER, WIDTH)), default=0)
        return (across, across, m[HEIGHT]) if across and HEIGHT in m else None
    if category in PLANTS:
        pot = m.get(POT) or m.get(DIAMETER)
        height = m.get(PLANT_HEIGHT) or m.get(HEIGHT)
        if category == "small_plant" and pot and not height and pot <= 15:
            height = 2 * pot  # IKEA non sempre la indica: stima prudente per un vasetto
        if not (pot and height):
            return None
        fits = height <= SMALL_PLANT if category == "small_plant" else height >= TALL_PLANT
        return (pot, pot, height) if fits else None
    height = m.get(HEADBOARD) if category == "bed" else None
    height = height or m.get(HEIGHT) or m.get(BACK_HEIGHT)
    full_width = m.get(WIDTH) or m.get(MAX_WIDTH)
    full_depth = m.get(DEPTH) or m.get(MAX_DEPTH)  # il massimo copre la chaise-longue
    if category == "bed":
        width, depth = m.get(WIDTH), m.get(LENGTH)
    elif DIAMETER in m and category in ("table", "coffee_table"):
        width = depth = m[DIAMETER]
    elif full_depth:
        width, depth = full_width, full_depth
    else:
        # tavoli e scrivanie: lunghezza = lato lungo; se allungabili conta il massimo
        width, depth = m.get(MAX_LENGTH) or m.get(LENGTH), m.get(WIDTH)
    if not (width and depth and height):
        return None
    return width, depth, height


def wanted(category: str, product: dict) -> bool:
    _, filter_class, prefix = CATEGORIES[category]
    excluded = EXCLUDE_LAMPS if category in LAMPS else EXCLUDE
    if category in PLANTS:
        excluded = ("sospensione",)  # "da interno/esterno" non è un mobile da giardino
    kind = str(product.get("typeName", "")).lower()
    if filter_class and product.get("filterClass") != filter_class:
        return False
    if category in PLANTS:  # le piante da appendere si riconoscono dal disegno
        kind_and_design = f"{kind} {str(product.get('validDesignText', '')).lower()}"
    else:
        kind_and_design = kind
    return kind.startswith(prefix) and not any(
        re.search(rf"\b{word}", kind_and_design) for word in excluded
    )


def colour(product: dict) -> tuple[str, bool] | None:
    """(colore, è_stimato). None se non si riesce a stabilirlo."""
    listed = product.get("colors") or []
    if listed and listed[0].get("hex"):
        return listed[0]["hex"], False
    text = str(product.get("validDesignText", "")).lower()
    for word in re.findall(r"[a-zà-ù]+(?:-[a-zà-ù]+)?", text):
        if word in COLOUR_WORDS:
            return COLOUR_WORDS[word], True
    return None


def to_record(category: str, product: dict, info: dict) -> dict | None:
    """Unisce ricerca e misure. None se manca qualcosa di indispensabile."""
    size = sizes(category, measures(info))
    colours = colour(product)
    price = (product.get("salesPrice") or {}).get("numeral")
    if size is None or colours is None or price is None or not product.get("itemNo"):
        return None
    name = f"{product.get('name', '')} - {product.get('typeName', '')}"
    if product.get("validDesignText"):
        name += f" ({product['validDesignText']})"
    record = {
        "id": f"ikea-{product['itemNo']}",
        "name": name,
        "category": category,
        "width": size[0],
        "depth": size[1],
        "height": size[2],
        "price": price,
        "color": colours[0],
        "color_estimated": colours[1],
        "source": "ikea",
        "url": product.get("pipUrl"),
        "image": product.get("mainImageUrl"),
    }
    return record if parse_item(record) else None


class IkeaClient:
    def __init__(self, country: str = "it", language: str = "it"):
        # il Python di macOS usa LibreSSL: l'avviso di urllib3 non serve a nulla
        warnings.filterwarnings("ignore", message=".*OpenSSL 1.1.1.*")
        try:
            import ikea_api
        except ImportError as error:
            raise CatalogError("manca la libreria: pip install -r requirements.txt") from error
        self._api = ikea_api
        self._constants = ikea_api.Constants(country=country, language=language)

    def search(self, query: str, limit: int = 24) -> list[dict]:
        endpoint = self._api.Search(self._constants).search(query, limit=limit)
        data = self._api.run(endpoint)
        items = data["searchResultPage"]["products"]["main"]["items"]
        return [entry["product"] for entry in items if "product" in entry]

    def details(self, codes: list[str]) -> dict[str, dict]:
        if not codes:
            return {}
        # il servizio vuole i codici uniti da virgole in un solo parametro
        endpoint = self._api.IngkaItems(self._constants).get_items([",".join(codes)])
        data = self._api.run(endpoint)
        return {entry["itemKey"]["itemNo"]: entry for entry in data["data"]}


def fetch_catalog(
    path: str | Path,
    client=None,
    limit: int = 40,
    delay: float = 1.0,
    log=print,
    only: tuple[str, ...] = (),
) -> int:
    """Costruisce il catalogo e lo salva. Ritorna il numero di prodotti.

    Con `only` scarica soltanto quelle categorie e le aggiunge al catalogo che
    c'è già, senza toccare gli altri prodotti.
    """
    unknown = set(only) - set(CATEGORIES)
    if unknown:
        raise CatalogError(f"categorie sconosciute: {', '.join(sorted(unknown))}")
    records: dict[str, dict] = {}
    if only:
        try:
            kept = json.loads(Path(path).read_text(encoding="utf-8"))["items"]
            records = {r["id"]: r for r in kept if r["category"] not in only}
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise CatalogError(f"serve un catalogo a cui aggiungere: {path} ({error})") from error
    client = client or IkeaClient()
    failed = []
    chosen = [(c, spec) for c, spec in CATEGORIES.items() if not only or c in only]
    for index, (category, (query, _, _)) in enumerate(chosen):
        if index:
            time.sleep(delay)
        try:
            products = [p for p in client.search(query, limit) if wanted(category, p)]
            details = client.details([p["itemNo"] for p in products])
        except Exception as error:  # rete o formato cambiato: si segnala e si continua
            failed.append(category)
            log(f"{category}: errore ({type(error).__name__}: {str(error)[:150]})")
            continue
        found = 0
        for product in products:
            record = to_record(category, product, details.get(product["itemNo"], {}))
            if record and record["id"] not in records:
                records[record["id"]] = record
                found += 1
        if not found:
            failed.append(category)
        log(f"{category}: {found} prodotti completi su {len(products)} adatti")
    if failed:
        # meglio tenere il catalogo di prima che salvarne uno incompleto
        raise CatalogError(f"catalogo non salvato, categorie vuote: {', '.join(failed)}")
    data = {
        "note": "Dati scaricati da IKEA Italia, solo per uso didattico",
        "fetched": date.today().isoformat(),
        "items": list(records.values()),
    }
    path = Path(path)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)
    return len(records)
