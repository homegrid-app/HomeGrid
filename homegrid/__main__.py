"""Uso: python -m homegrid {serve|fetch|models|probe|generate|prepare|train}; --help per i dettagli."""

from __future__ import annotations

import argparse
import json
import sys

from . import api, models3d, procthor
from . import model as brain
from .catalog import IKEA_PATH, CatalogError, LocalCatalog
from .ikea import IkeaClient, fetch_catalog
from .server import make_server


def main() -> int:
    parser = argparse.ArgumentParser(prog="homegrid")
    parser.add_argument("--catalog", help="file JSON del catalogo (predefinito: IKEA, se scaricato)")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="avvia l'API in locale")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--host", default="127.0.0.1", help="indirizzo di ascolto (0.0.0.0 per la rete)")
    serve.add_argument("--allow-origin", help="origine extra ammessa per la UI")

    generate = commands.add_parser("generate", help="genera un layout da un file JSON")
    generate.add_argument("request")

    fetch = commands.add_parser("fetch", help="scarica il catalogo da IKEA")
    fetch.add_argument("--limit", type=int, default=40, help="risultati per categoria")
    fetch.add_argument("--only", help="categorie da aggiungere, separate da virgole")

    commands.add_parser("models", help="scarica i modelli 3D dei prodotti IKEA")

    probe = commands.add_parser("probe", help="prova una ricerca IKEA dal vivo")
    probe.add_argument("query")

    prepare = commands.add_parser("prepare", help="converte le case di ProcTHOR-10K")
    prepare.add_argument("houses", nargs="?", default=procthor.FOLDER / "train.jsonl.gz")
    prepare.add_argument("--assets", default=procthor.FOLDER / "asset-database.json")
    prepare.add_argument("--out", default=procthor.DATA / "rooms.nosync.jsonl")
    prepare.add_argument("--limit", type=int, help="usa solo le prime N case")

    train = commands.add_parser("train", help="addestra il modello")
    train.add_argument("rooms", nargs="?", default=procthor.DATA / "rooms.nosync.jsonl")
    train.add_argument("--epochs", type=int, default=4)
    train.add_argument("--limit", type=int, help="usa solo le prime N stanze")
    train.add_argument("--out", default=brain.PATH)

    args = parser.parse_args()
    try:
        if args.command == "probe":
            products = IkeaClient().search(args.query, limit=3)
            print(json.dumps(products, indent=2, ensure_ascii=False))
            return 0
        if args.command == "fetch":
            path = args.catalog or IKEA_PATH
            only = tuple(args.only.split(",")) if args.only else ()
            count = fetch_catalog(path, limit=args.limit, only=only)
            print(f"{count} prodotti salvati in {path}")
            return 0
        if args.command == "prepare":
            count = procthor.prepare(args.houses, args.assets, args.out, args.limit)
            print(f"{count} stanze salvate in {args.out}")
            return 0
        if args.command == "train":
            trained = brain.train(brain.read_rooms(args.rooms, args.limit), args.epochs)
            trained.save(args.out)
            print(json.dumps(trained.info, indent=2))
            print(f"categorie affidate al modello: {', '.join(sorted(trained.categories)) or 'nessuna'}")
            print(f"modello salvato in {args.out}")
            return 0
        catalog = LocalCatalog(args.catalog)
        if args.command == "models":
            count = models3d.fetch_models(catalog.all())
            print(f"{count} modelli 3D in {models3d.FOLDER}")
            return 0
        files = models3d.available()
        catalog.adjust(lambda items: models3d.real_sizes(items, files))
        if args.command == "generate":
            with open(args.request, encoding="utf-8") as file:
                response = api.generate(json.load(file), catalog, brain.load(), files)
            print(json.dumps(response, indent=2, ensure_ascii=False))
            return 0
        server = make_server(catalog, args.port, args.allow_origin, brain.load(), files, args.host)
        print(f"HomeGrid su http://{args.host}:{args.port} (Ctrl+C per uscire)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0
    except Exception as error:
        print(f"errore: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
