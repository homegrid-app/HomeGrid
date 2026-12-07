# HomeGrid

HomeGrid arreda una stanza vera con prodotti IKEA Italia veri, dentro un budget. Dai le misure, il tipo di stanza, porte, finestre e quanto vuoi spendere: HomeGrid sceglie i mobili, li dispone senza sovrapposizioni dentro i muri, aggiunge lampade e piante e propone colori per pareti e mobili.

Le posizioni vengono da una rete neurale propria addestrata su ProcTHOR-10K (9.009 stanze). Su 907 stanze mai viste sceglie la posizione migliore tra due nell'86,8% dei casi, contro il 53,1% delle regole semplici.

## Avvio

```bash
./run.sh
```

Poi apri <http://127.0.0.1:8000>. Alla prima esecuzione lo script:

- crea l'ambiente virtuale `.venv.nosync` con il Python di macOS;
- installa `requirements.txt`;
- scarica il catalogo IKEA, se manca. Senza connessione usa `data/catalog.sample.json`.

Il suffisso `.nosync` tiene l'ambiente fuori da iCloud.

| Cosa | Comando |
|---|---|
| Altra porta | `./run.sh --port 8123` |
| Riscaricare il catalogo IKEA | `.venv.nosync/bin/python -m homegrid fetch` |
| Scaricare i modelli 3D IKEA | `.venv.nosync/bin/python -m homegrid models` |
| Generare da file | `.venv.nosync/bin/python -m homegrid generate examples/richiesta.json` |
| Preparare i dati ProcTHOR | `.venv.nosync/bin/python -m homegrid prepare` |
| Addestrare il modello | `.venv.nosync/bin/python -m homegrid train` |
| Test | `.venv.nosync/bin/python -m unittest discover -s tests` |

Nel repository non ci sono il catalogo IKEA scaricato (`data/catalog.ikea.json`), i modelli 3D (`data/models.nosync`) e il dataset ProcTHOR (`data/procthor.nosync`). I comandi della tabella li ricreano. Il modello addestrato (`data/model.json`) è incluso.

## Struttura

```text
homegrid/        backend Python, solo libreria standard + ikea_api
  server.py      server HTTP: API e file di web/
  api.py         /api/generate, /api/info, /api/room-types
  layout.py      disposizione e controllo di validità
  model.py       rete neurale delle posizioni
  budget.py      scelta dei prodotti nel budget
  colors.py      palette e contrasto
  ikea.py        download e conversione del catalogo IKEA
  procthor.py    conversione di ProcTHOR-10K
web/             frontend in HTML, CSS e JavaScript, senza build
  index.html     landing page
  app.html       planner (pianta, 3D, pareti, isometrica)
  viewer.js      vista 3D con three.js (web/vendor/three)
  prototypes/    dieci direzioni di landing (v1–v10) e due planner (app-v8, app-v10)
tests/           test unittest
plans/           piani per le animazioni del planner
```

I dettagli tecnici sono in [ARCHITECTURE.md](ARCHITECTURE.md), il contesto di prodotto in [PRODUCT.md](PRODUCT.md).

## Prototipi

Con il server avviato:

- <http://127.0.0.1:8000/prototypes/index.html>: le dieci landing. Sulle pagine, i tasti `1`–`9` e `0` cambiano versione e `H` torna all'indice.
- <http://127.0.0.1:8000/prototypes/app-v8.html> e <http://127.0.0.1:8000/prototypes/app-v10.html>: il planner con l'identità di v8 e di v10. I tasti `1` e `2` passano dall'uno all'altro.

I prezzi vengono dal catalogo IKEA Italia del 27 novembre 2026: prezzi e disponibilità vanno verificati su ikea.com.
