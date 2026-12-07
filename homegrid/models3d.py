"""Modelli 3D veri dei prodotti IKEA, scaricati in locale.

IKEA pubblica i modelli (GLB) solo per una parte dei prodotti. Il browser non può
caricarli dal sito di IKEA (rifiuta le richieste da altri siti), quindi si
scaricano una volta e li serve il server di HomeGrid. Sono di proprietà di IKEA:
solo per uso scolastico in locale, non vanno pubblicati né ridistribuiti.
"""

from __future__ import annotations

import itertools
import json
import math
import re
import struct
import time
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from .models import Item

FOLDER = Path(__file__).resolve().parent.parent / "data" / "models.nosync"
HOST = "web-api.ikea.com"
MAX_BYTES = 20_000_000  # oltre questa dimensione non è un mobile ragionevole
MAX_TRIES = 4  # indirizzi di una pagina da provare prima di rinunciare
TOLERANCE = 2  # cm: sotto questa differenza valgono le misure del catalogo
IDENTITY = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def choose_url(metadata: dict) -> str | None:
    """L'indirizzo del GLB da usare, preferendo quello non compresso."""
    found = [
        m for m in metadata.get("models", [])
        if urlsplit(m["url"]).scheme == "https"
        and urlsplit(m["url"]).hostname == HOST
        and urlsplit(m["url"]).path.endswith(".glb")
        and "/geomagical/" not in m["url"]  # questi indirizzi rispondono sempre 404
        and "IT" in m.get("markets", [])
    ]
    found.sort(key=lambda m: m.get("format") != "glb")
    return found[0]["url"] if found else None


def page_urls(page: str, code: str) -> list[str]:
    """Gli indirizzi GLB del prodotto `code` citati nella sua pagina, dal migliore.

    La pagina elenca molti più modelli del servizio usato da choose_url. Prima la
    serie 1.2 (modelli dettagliati, qualità rqp3 compressa, che pesa meno), poi i
    modelli semplificati "geomagical".
    """
    text = page.replace("\\u002F", "/").replace("\\/", "/")
    prefix = f"https://{HOST}/dimma/assets/"
    found = {
        url for url in re.findall(re.escape(prefix) + r"[A-Za-z0-9_.+/-]+?\.glb", text)
        # la pagina può citare altri prodotti: il codice deve essere nel percorso
        if f"/{code}/" in url
    }

    def rank(url: str):
        quality = re.search(r"/rqp(\d)/", url)
        return (
            "/geomagical/" in url,
            -int(quality.group(1)) if quality else 0,
            "draco" not in url,
            url,
        )

    return sorted(found, key=rank)


def available(folder: Path = FOLDER) -> dict[str, Path]:
    """id del prodotto -> file del modello, solo per quelli davvero presenti."""
    try:
        names = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        return {
            key: folder / name
            for key, name in names.items()
            # il nome deve essere un semplice file dentro la cartella
            if Path(name).name == name and (folder / name).is_file()
        }
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _times(a: list, b: list) -> list:
    """Prodotto di matrici 4x4 per colonne, come in glTF."""
    return [
        sum(a[k * 4 + row] * b[column * 4 + k] for k in range(4))
        for column in range(4)
        for row in range(4)
    ]


def _matrix(node: dict) -> list:
    if "matrix" in node:
        return node["matrix"]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    tx, ty, tz = node.get("translation", (0, 0, 0))
    return [
        (1 - 2 * (y * y + z * z)) * sx, 2 * (x * y + z * w) * sx, 2 * (x * z - y * w) * sx, 0,
        2 * (x * y - z * w) * sy, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z + x * w) * sy, 0,
        2 * (x * z + y * w) * sz, 2 * (y * z - x * w) * sz, (1 - 2 * (x * x + y * y)) * sz, 0,
        tx, ty, tz, 1,
    ]


def bounds(path: Path) -> tuple[float, float, float] | None:
    """Ingombro (x, y, z) in cm di un file GLB, letto dalla sua intestazione.

    None se il file non si lascia leggere.
    """
    try:
        with open(path, "rb") as file:
            magic, _, _, length, kind = struct.unpack("<4sIII4s", file.read(20))
            if magic != b"glTF" or kind != b"JSON" or length > MAX_BYTES:
                return None
            data = json.loads(file.read(length))
        nodes = data["nodes"]
        low, high = [math.inf] * 3, [-math.inf] * 3
        scene = data["scenes"][data.get("scene", 0)]
        pending = [(index, IDENTITY) for index in scene["nodes"]]
        seen = set()
        while pending:
            index, parent = pending.pop()
            if index in seen:  # un file corretto è un albero: niente cicli
                continue
            seen.add(index)
            node = nodes[index]
            world = _times(parent, _matrix(node))
            pending.extend((child, world) for child in node.get("children", ()))
            if "mesh" not in node:
                continue
            for primitive in data["meshes"][node["mesh"]]["primitives"]:
                accessor = data["accessors"][primitive["attributes"]["POSITION"]]
                for corner in itertools.product(*zip(accessor["min"], accessor["max"])):
                    for axis in range(3):
                        value = world[12 + axis] + sum(
                            world[k * 4 + axis] * corner[k] for k in range(3)
                        )
                        low[axis] = min(low[axis], value)
                        high[axis] = max(high[axis], value)
        size = [high[axis] - low[axis] for axis in range(3)]
        if not all(math.isfinite(v) and v > 0 for v in size):
            return None
        unit = 0.1 if max(size) > 20 else 100  # alcuni modelli sono in millimetri
        return tuple(v * unit for v in size)
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error):
        return None


def real_sizes(items: list[Item], files: dict[str, Path]) -> list[Item]:
    """Allarga i mobili il cui modello 3D occupa più spazio di quanto dice il catalogo.

    Capita con ripiani laterali, penisole o misure di catalogo incomplete: la
    disposizione deve riservare lo spazio di ciò che poi si vede. Non rimpicciolisce.
    """
    result = []
    for item in items:
        size = bounds(files[item.id]) if item.id in files else None
        if size:
            across, tall, deep = size
            # come il visualizzatore: il modello può avere larghezza e profondità scambiate
            straight = abs(across - item.width) + abs(deep - item.depth)
            turned = abs(deep - item.width) + abs(across - item.depth)
            if turned + 10 < straight:
                across, deep = deep, across
            changes = {
                name: math.ceil(real)
                for name, real in (("width", across), ("depth", deep), ("height", tall))
                if real > getattr(item, name) + TOLERANCE
            }
            if changes:
                item = replace(item, from_model=True, **changes)
        result.append(item)
    return result


def _candidates(session, api, item: Item, code: str) -> list[str]:
    """Gli indirizzi da provare: prima il servizio 3D, poi la pagina del prodotto."""
    import ikea_api

    try:
        url = choose_url(ikea_api.run(api.get_item(code)))
    except ikea_api.exceptions.ItemFetchError:
        url = None
    first = [url] if url else []
    page = urlsplit(item.url or "")
    if page.scheme != "https" or page.hostname != "www.ikea.com":
        return first
    # la pagina serve anche di riserva: alcuni indirizzi del servizio sono morti
    response = session.get(item.url, timeout=30)
    response.raise_for_status()
    return first + [u for u in page_urls(response.text, code) if u != url][:MAX_TRIES]


def _download(session, url: str, path: Path) -> None:
    temporary = path.with_suffix(".tmp")
    with session.get(url, timeout=60, stream=True, allow_redirects=False) as response:
        response.raise_for_status()
        size = 0
        with open(temporary, "wb") as output:
            for block in response.iter_content(65536):
                size += len(block)
                if size > MAX_BYTES:
                    raise ValueError("file troppo grande")
                output.write(block)
    with open(temporary, "rb") as check:
        if check.read(4) != b"glTF":
            raise ValueError("non è un file GLB")
    temporary.replace(path)


def fetch_models(items: list[Item], folder: Path = FOLDER, pause: float = 0.3, log=print) -> int:
    """Cerca e scarica i modelli dei prodotti IKEA del catalogo. Riparte da dove era."""
    import ikea_api
    import requests

    api = ikea_api.RoteraItem(ikea_api.Constants(country="it", language="it"))
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {key: path.name for key, path in available(folder).items()}
    missing = failed = 0
    with requests.Session() as session:
        session.headers["User-Agent"] = "Mozilla/5.0"
        for number, item in enumerate(items, 1):
            code = item.id.rpartition("-")[2]
            if item.source != "ikea" or item.id in manifest or not code.isalnum():
                continue
            try:
                urls = _candidates(session, api, item, code)
                if not urls:
                    missing += 1  # IKEA non pubblica un modello per questo prodotto
                    continue
                for url in urls:
                    try:
                        _download(session, url, folder / f"{code}.glb")
                        break
                    except requests.HTTPError:
                        if url == urls[-1]:
                            raise
                manifest[item.id] = f"{code}.glb"
                (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            except (OSError, ValueError, KeyError, TypeError, requests.RequestException) as error:
                failed += 1
                log(f"  {item.id}: {error}")
            finally:
                time.sleep(pause)
            if number % 50 == 0:
                log(f"  controllati {number}/{len(items)} prodotti, {len(manifest)} modelli")
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    log(f"  senza modello: {missing}, errori: {failed}")
    return len(manifest)
