# HomeGrid — Architettura dell'MVP

Aggiornato il 27/11/2026.

## 1. Avvio

```bash
./run.sh
```

Poi aprire <http://127.0.0.1:8000>. Alla prima esecuzione lo script crea l'ambiente virtuale `.venv.nosync`, installa `requirements.txt` e scarica il catalogo IKEA se manca. Il suffisso `.nosync` serve a non far sincronizzare l'ambiente su iCloud.

| Cosa | Comando (da questa cartella) |
|---|---|
| Altra porta | `./run.sh --port 8123` |
| Riscaricare il catalogo | `.venv.nosync/bin/python -m homegrid fetch` |
| Aggiornare solo alcune categorie | `.venv.nosync/bin/python -m homegrid fetch --only floor_lamp,plant` |
| Scaricare i modelli 3D | `.venv.nosync/bin/python -m homegrid models` (sezione 6) |
| Provare una ricerca IKEA | `.venv.nosync/bin/python -m homegrid probe billy` |
| Generare da file | `.venv.nosync/bin/python -m homegrid generate examples/richiesta.json` |
| Preparare i dati di addestramento | `.venv.nosync/bin/python -m homegrid prepare` (sezione 8) |
| Addestrare il modello | `.venv.nosync/bin/python -m homegrid train` |
| Test | `.venv.nosync/bin/python -m unittest discover -s tests` |

L'ambiente usa il Python di macOS (`/usr/bin/python3`, 3.9). `run.sh` imposta `PYTHONDONTWRITEBYTECODE=1` per non creare cartelle `__pycache__`.

## 2. Stato

| Funzione | Stato |
|---|---|
| Stanza rettangolare con misure e tipo | Fatto |
| Prodotti veri da IKEA Italia | Fatto (copia locale) |
| Scelta automatica o manuale dei mobili | Fatto |
| Disposizione senza sovrapposizioni, dentro i muri | Fatto |
| Rimescola posizioni | Fatto |
| Budget totale e per mobile | Fatto |
| Colore pareti, palette, contrasto | Fatto (colore del pavimento no) |
| Porte e finestre | Fatto |
| Palette scelta per i mobili | Fatto |
| Pianta, vista 3D isometrica, prospetti delle quattro pareti | Fatto |
| Lampade, piante e piantine | Fatto |
| Interfaccia pastello con tema chiaro e scuro | Fatto |
| Rete neurale propria per le posizioni | Addestrata su ProcTHOR-10K |
| Visualizzatore 3D con modelli veri IKEA | Fatto, modello disponibile per 407 prodotti su 460 |
| Lettore del dataset ProcTHOR-10K | Fatto, 9009 stanze |
| Stanze non rettangolari | Non fatto |

## 3. Struttura

```text
HomeGrid/
├── run.sh, requirements.txt
├── homegrid/
│   ├── models.py     dati: Room, Opening, Item, Rect, Placement
│   ├── ikea.py       scarica e converte i prodotti IKEA
│   ├── catalog.py    legge il catalogo da file JSON
│   ├── rooms.py      tipi di stanza e scelta dei mobili
│   ├── model.py      rete neurale: ingressi, addestramento, valutazione
│   ├── procthor.py   converte ProcTHOR-10K nel formato di addestramento
│   ├── layout.py     disposizione e controllo di validità
│   ├── decor.py      aggiunge lampade e piante a mobili già disposti
│   ├── colors.py     contrasto e abbinamenti
│   ├── budget.py     controllo della spesa
│   ├── models3d.py   scarica ed elenca i modelli 3D IKEA
│   ├── api.py        richiesta JSON -> risposta JSON
│   ├── server.py     server HTTP: API e interfaccia
│   └── __main__.py   comandi serve / fetch / models / probe / generate / prepare / train
├── web/              interfaccia (HTML, CSS, JavaScript), vendor/three
├── data/             catalog.ikea.json, catalog.sample.json, model.json, models.nosync/
├── examples/richiesta.json
└── tests/
```

```mermaid
flowchart LR
    IKEA[API IKEA] -->|fetch, ogni tanto| F[ikea.py] --> J[(catalog.ikea.json)]
    UI[web/] -->|JSON| S[server.py] --> A[api.py: valida]
    J --> C[catalog.py] --> R
    R[rooms.py: sceglie] --> L[layout.py: dispone e valida]
    L --> E[decor.py: lampade e piante]
    D[(ProcTHOR-10K)] -->|prepare| P[procthor.py] --> T[model.py: train] --> M[(model.json)]
    M -.facoltativo.-> L
    E --> K[colors.py + budget.py]
    K -->|JSON| UI
```

Dipendenze esterne: `ikea_api[requests]` 2.4.0 e `brotli` (le risposte di IKEA sono compresse in questo formato), usate solo da `fetch`, `models` e `probe`. Il resto in Python è libreria standard. Nel browser c'è three.js (sezione 6), salvata nel progetto: dall'esterno l'interfaccia carica solo le foto dei prodotti, prese dai server IKEA senza indicare la pagina di provenienza (se non arrivano resta il colore del prodotto); i link aprono il sito IKEA.

## 4. Dati IKEA (`ikea.py`)

Libreria: [vrslev/ikea-api-client](https://github.com/vrslev/ikea-api-client), **archiviata nel 2024**. Al 27/11/2026 le due chiamate usate funzionano.

Per ognuna delle 18 categorie:

1. `Search` con una parola italiana (40 risultati): nome, tipo, prezzo, colori, immagine, link.
2. Filtro su categoria IKEA e inizio del nome del tipo (per escludere, per esempio, i mobili per bambini).
3. `IngkaItems`, con i codici uniti da virgole in un'unica richiesta: misure.
4. Conversione in record; si scartano quelli senza misure, prezzo o colore.

Circa 36 richieste in tutto (una ricerca e una richiesta di misure per categoria), con una pausa di un secondo tra le categorie. Se anche una sola categoria resta vuota, il file precedente **non viene sovrascritto**.

Convenzione sulle misure: `width` è il lato appoggiato al muro, `depth` va da dietro a davanti.

| Caso | width | depth |
|---|---|---|
| Letto | Larghezza | Lunghezza |
| Mobile con Profondità | Larghezza | Profondità (massima se c'è la chaise-longue) |
| Tavolo, scrivania senza Profondità | Lunghezza (massima se allungabile) | Larghezza |
| Tavolo rotondo | Diametro | Diametro |
| Lampada | il maggiore tra base, paralume, diametro e larghezza | uguale a width |
| Pianta | diametro del vaso | uguale a width |

Per le piante l'altezza è quella indicata per la pianta; se a una piantina manca e il vaso è al massimo di 15 cm, si stima il doppio del vaso. Si escludono lampade ad arco o da parete e piante da appendere al soffitto.

Catalogo scaricato il 27/11/2026: **460 prodotti** (382 mobili, 33 lampade da terra, 19 da tavolo, 10 piante, 16 piantine). Per 56 il colore non era indicato ed è **stimato** dalle parole della descrizione (`color_estimated: true`, segnalato nell'interfaccia). Le categorie con meno prodotti sono comodini (7) e frigoriferi (11).

Limiti: prezzi e disponibilità sono quelli del giorno del download; per ogni prodotto si usa il primo colore elencato; la classificazione e le misure non sono state controllate una per una. I dati sono di IKEA: uso solo didattico, da non pubblicare. Se il servizio smette di funzionare, il file già scaricato resta utilizzabile.

`data/catalog.sample.json` contiene prodotti **inventati**: serve ai test e come ripiego se il file IKEA manca (l'interfaccia lo avvisa).

## 5. API

Il server ascolta solo in locale. Accetta chiamate da pagine su `localhost` o `127.0.0.1`; per altre origini c'è `--allow-origin` con il comando `serve`.

| Metodo | Indirizzo | A cosa serve |
|---|---|---|
| GET | `/` | interfaccia |
| GET | `/api/info` | catalogo in uso, categorie con almeno un prodotto (`categories`) e modello addestrato (`null` se manca) |
| GET | `/api/room-types` | tipi di stanza e mobili previsti |
| GET | `/models/<id>.glb` | modello 3D di un prodotto, solo se scaricato |
| GET | `/api/catalog?q=&category=` | ricerca (massimo 200 risultati) |
| POST | `/api/generate` | genera un arredamento |

### Richiesta

```json
{
  "room": {
    "width": 400, "depth": 350, "type": "bedroom", "wall_color": "#f2efe8",
    "openings": [
      { "type": "door", "wall": "south", "offset": 20, "width": 90 },
      { "type": "window", "wall": "north", "offset": 140, "width": 120, "sill": 90 }
    ]
  },
  "items": [ { "id": "ikea-19507136", "quantity": 2 }, { "category": "chair" } ],
  "budget": { "total": 800, "per_item": 300 },
  "seed": 42,
  "use_model": true,
  "prefer_models": true,
  "palette": ["#d4ae7a", "#721c1c"]
}
```

| Campo | Obbligatorio | Note |
|---|---|---|
| `room.width`, `room.depth` | sì | cm, da 100 a 2000 |
| `room.type` | sì | `bedroom`, `living_room`, `kitchen`, `study` |
| `room.wall_color` | no | `#rrggbb`, predefinito bianco |
| `room.openings` | no | massimo 12. `type` (`door`, `window`), `wall` (`north`, `east`, `south`, `west`) e `offset` obbligatori; `width` 30–400, `sill` 0–250, `height` 30–300 (predefiniti: porta 90×210, finestra 120×120 con davanzale 90). Devono stare nel muro senza sovrapporsi |
| `items` | no | ogni voce ha `id` o `category`, `quantity` da 1 a 10, massimo 30 pezzi. Qualunque categoria va bene in qualunque stanza; una categoria sconosciuta dà errore 400. Se manca si usa l'elenco del tipo di stanza |
| `budget.total`, `budget.per_item` | no | euro |
| `seed` | no | intero; se manca viene estratto e restituito |
| `palette` | no | da 0 a 6 colori `#rrggbb`: la scelta automatica preferisce i prodotti di colore vicino |
| `prefer_models` | no | `true`: la scelta automatica prende, quando ce ne sono di acquistabili, solo prodotti con un modello 3D |
| `use_model` | no | `false` ignora il modello addestrato; se il modello manca si usano comunque le regole |

### Risposta

| Campo | Contenuto |
|---|---|
| `seed`, `room` | seme usato e stanza |
| `placements[]` | `item` (id, name, category, width, depth, height, price, color, color_estimated, source, url, image, from_model), `x`, `y`, `footprint_width`, `footprint_depth`, `rotation`, `wall`, `elevation` (altezza da terra, 0 per ciò che sta sul pavimento), `support` (posizione in `placements` del mobile che lo regge, oppure `null`), `model` (indirizzo del file 3D oppure `null`) |
| `unplaced[]` | mobili scelti che non entrano |
| `skipped[]` | `category` e `reason` dei mobili non scelti |
| `budget` | `total`, `max_total`, `max_item`, `remaining`, `over_total`, `over_items`, `ok` |
| `colors` | `palette`, `chosen` (palette scelta), `text_on_wall`, `min_contrast`, `items[]` con `ratio`, `passes`, `harmony`, `in_palette` (`null` senza palette) |
| `model` | `used` (il modello ha deciso almeno un mobile piazzato) e `categories` (categorie che conosce) |
| `warnings[]`, `elapsed_ms` | messaggi e tempo di calcolo |

Errori: 400 con `{"error": "..."}`, 404 per indirizzi sconosciuti, 500 per errori interni.

### Disegnare la stanza

- `room.openings[]` torna con `kind` (`door` o `window`), `wall`, `offset`, `width`, `sill`, `height`. `offset` si misura da ovest sui muri nord e sud, da nord sui muri est e ovest.
- Origine in alto a sinistra, `x` verso destra, `y` verso il basso, in cm. Muro nord: `y = 0`.
- Il rettangolo `x`, `y`, `footprint_width`, `footprint_depth` ha la rotazione **già applicata**.
- `rotation`: `0` retro a nord, `90` retro a est, `180` retro a sud, `270` retro a ovest.
- `wall`: muro di appoggio oppure `null`.
- Ciò che ha `support` sta dentro il rettangolo del mobile che lo regge, all'altezza `elevation`.

## 6. Interfaccia (`web/`)

Colori pastello, tema chiaro e scuro (`style.css`): in partenza segue il sistema, il pulsante in alto lo cambia e il browser ricorda la scelta. I colori sono variabili CSS, lette anche dai disegni e dalla vista 3D. Le 29 coppie testo/sfondo controllate hanno contrasto di almeno 5,1 nel tema chiaro e 6,7 in quello scuro (soglia 4,5).

A sinistra si impostano stanza, mobili, luci e piante, palette, budget, porte e finestre. A destra ci sono il riepilogo, le viste a schede e le schede dei prodotti con foto, misure, colore, contrasto e prezzo. Le palette pronte stanno in `app.js` (`PRESETS`), i colori rapidi delle pareti in `WALL_COLOURS`. Sotto l'elenco, "Altro tipo di mobile…" e "+ Aggiungi" mettono nella stanza una categoria che il suo tipo non prevede (per esempio una lampada da terra in camera o una poltrona nello studio): compare con quantità 1 e si sceglie come le altre. Cambiando tipo di stanza l'elenco riparte da quello predefinito. Appena l'elenco è modificato, tutti i mobili richiesti contano come indispensabili per il budget.

"Arreda la stanza" sceglie di nuovo prodotti e posizioni; "Rimescola posizioni" mantiene i prodotti ma legge stanza e aperture dal modulo.

| Vista | File | Note |
|---|---|---|
| 3D | `viewer.js` | modelli veri con three.js, ombre, parquet, porte e finestre con cornice; "Luci serali" accende le lampade, "Dall'alto" e "Ricentra" cambiano visuale |
| Pianta | `app.js` | blocchi in scala; il lato spesso è il retro del mobile, il tratteggio è lo spazio della porta; lampade e piante sono tonde |
| Pareti | `views.js` | una vista frontale per muro, come la si vede da dentro, altezza fissa 270 cm. Compaiono i prodotti appoggiati a quel muro e ciò che ci sta sopra |
| Isometrica | `views.js` | assonometria in SVG, senza librerie; "Ruota di 90°" gira la stanza. Sono disegnati solo i due muri di fondo |

Nelle viste di `views.js` i prodotti sono parallelepipedi con le loro misure.

### Modelli 3D veri (`models3d.py`, `viewer.js`)

`python -m homegrid models` cerca il modello GLB di ogni prodotto del catalogo e lo salva in `data/models.nosync/` con un elenco (`manifest.json`); rilanciandolo scarica solo quelli mancanti. Dopo, riavviare il server. Le fonti sono due, in quest'ordine:

1. il servizio 3D usato dalla libreria `ikea_api` (rotera), che oggi risponde solo per una parte dei prodotti;
2. la pagina del prodotto su ikea.com, che elenca molti più modelli: serie 1.2 (qualità `rqp3`, compressa) oppure, se manca, quelli semplificati "geomagical".

Il 27/11/2026 hanno un modello **407 prodotti su 460** (circa 380 MB in tutto, compresi 2 file di prodotti poi tolti dal catalogo):

| Categoria | Con modello | Categoria | Con modello |
|---|---|---|---|
| Armadio | 22 su 26 | Libreria | 23 su 26 |
| Base cucina | 7 su 21 | Mobile TV | 24 su 29 |
| Cassettiera | 40 su 40 | Poltrona | 24 su 25 |
| Comodino | 7 su 7 | Scrivania | 26 su 27 |
| Divano | 22 su 29 | Sedia | 38 su 39 |
| Frigorifero | 10 su 11 | Tavolino | 28 su 28 |
| Letto | 29 su 34 | Tavolo | 40 su 40 |
| Lampada da terra | 33 su 33 | Pianta | 10 su 10 |
| Lampada da tavolo | 18 su 19 | Piantina | 6 su 16 |

Nessuna base cucina da 60 cm ha un modello: nelle cucine scelte in automatico le basi sono disegnate dal programma.

- Il browser non può prendere i file da IKEA (le richieste da altre origini ricevono 403): li serve il server di HomeGrid, e solo quelli in elenco.
- Si scaricano solo file da `https://web-api.ikea.com`, che siano GLB e non superino 20 MB.
- Librerie: three.js 0.160.0 (licenza MIT) con decoder Draco (Apache-2.0), 8 file in `web/vendor/three/`, scaricati da cdn.jsdelivr.net con impronta SHA-256 verificata.
- Chi non ha un modello è disegnato dal programma con le sue misure: basi cucina con ante e piano, lampade, piante; gli altri mobili sono sagome del colore del prodotto.
- Ciò che è appoggiato su un mobile scende, con alcuni raggi, sul piano del modello caricato; se non trova una superficie plausibile usa l'altezza del catalogo.
- I letti IKEA sono strutture senza materasso: il visualizzatore ne disegna uno indicativo, che non entra nel prezzo. La base è all'altezza che i raggi incontrano scendendo sul modello (doghe o loro sostegno): misurata su tutti i letti con modello, va da 25 a 45 cm. Prima di una correzione i raggi partivano dalle coordinate della stanza invece che del mobile, e l'altezza risultava sbagliata. Almeno un modello (`ikea-30615549`) ha solo la trave centrale, senza doghe.
- Alcuni modelli dichiarano trasparenti parti che coprono le ante (specchi): per evitare che si veda attraverso o che sfarfallino, quelle parti scrivono la profondità e sono portate appena davanti. Un ambiente chiaro generato nel codice evita specchi neri. Su una striscia a specchio resta una leggera rigatura.
- Il modello conserva le sue misure. Se larghezza e profondità risultano scambiate viene girato di 90°. Il verso è stato controllato a occhio nel browser su letto, divano, poltrona, sedia, scrivania, cassettiera e armadio, e a campione sui modelli semplificati (divano, frigorifero, armadio, cassettiera, letto), **non** su tutti.
- Controllo di caricamento nel browser sui primi 340 modelli (mobili): 339 si aprono, `ikea-60590415` no e resta una sagoma. Quelli di lampade e piante **non** sono stati controllati tutti.
- Alcuni modelli occupano più spazio di quanto dice il catalogo (ripiani laterali, penisole, misure incomplete). All'avvio `real_sizes` legge l'ingombro dall'intestazione del GLB e, oltre 2 cm di differenza, allarga il mobile: la disposizione riserva così lo spazio di ciò che si vede (`from_model: true` e un avviso nella risposta). Non rimpicciolisce mai: i tavoli allungabili mostrati chiusi tengono le misure del catalogo. Il visualizzatore mostra comunque la sagoma se un modello supera il mobile di oltre 15 cm.
- La casella "Scegli prodotti con un modello 3D vero" è attiva in partenza: la scelta si limita ai prodotti con modello prima di guardare palette e abbinamento dei colori.
- I modelli sono di proprietà IKEA: solo uso scolastico in locale, da non pubblicare né ridistribuire.

Il server pubblica solo i file elencati in `server.PAGES`: chi ne aggiunge deve inserirli lì. I testi del catalogo vanno inseriti con `textContent`, mai con `innerHTML`.

## 7. Come funziona la logica

### Scelta (`rooms.py`)

1. Ogni tipo di stanza ha categorie in ordine di priorità, indispensabili o facoltative.
2. Si scartano i prodotti troppo grandi o oltre il prezzo massimo.
3. Si tiene da parte il costo minimo degli indispensabili.
4. Vince `abbinamento con le pareti + numero casuale`. Con una palette scelta vince invece `8 × vicinanza alla palette + numero casuale`: la vicinanza è la differenza CIELAB (ΔE 1976) dal colore più vicino, nulla oltre 60. Un mobile è "in palette" entro 25. Se nel catalogo non c'è un colore vicino, o il budget lo esclude, si prende il resto e lo si segnala. I mobili chiesti per `id` e "Rimescola posizioni" non cambiano prodotto.
5. Cucina: 4 basi (circa 240 cm). La scelta automatica usa moduli dritti da 60 cm, il primo da lavello e gli altri tre uguali.
6. Se un mobile scelto in automatico non entra, si riprova (fino a 3 volte) senza quel prodotto.

Non è un ottimizzatore: può saltare un facoltativo che con scelte diverse sarebbe rientrato. I mobili chiesti per `id` non vengono sostituiti.

### Disposizione (`layout.py`)

1. Prima i mobili da muro, poi i tavoli, infine sedie, comodini e tavolini; i più grandi per primi.
2. I mobili da muro scorrono lungo i muri a passi di 10 cm; i tavoli usano una griglia e cercano spazio per le sedie.
3. Posti naturali: tavolino davanti al divano. Le sedie stanno a filo del tavolo o della scrivania, rivolte verso di loro, prima nei posti ideali e poi scorrendo lungo il lato; se tra i mobili richiesti c'è un tavolo o una scrivania e lì non c'è posto, la sedia resta fuori ed è segnalata. Basi cucina e frigorifero si accostano in fila (frigorifero per ultimo) sullo stesso muro; tra i tentativi vince quello con meno interruzioni.
4. Vincoli: dentro la stanza, nessuna sovrapposizione, spazio libero davanti (60 cm armadio, 70 scrivania, 90 cucina). Un mobile che non rispetta i vincoli viene lasciato fuori e segnalato.
5. Aperture: davanti a ogni porta resta libero un quadrato di lato pari alla larghezza; davanti a una finestra (striscia di 10 cm) possono stare solo mobili alti al massimo quanto il davanzale.
6. Se c'è il modello e conosce la categoria, sceglie lui tra le 20 posizioni migliori per le regole più 20 estratte a caso; altrimenti vince il punteggio a regole. Il modello lavora solo nei primi 3 tentativi.
7. Fino a 30 tentativi, con un tetto sulle posizioni esaminate per limitare il tempo.
8. `validate()` ricontrolla il risultato prima di restituirlo.

A parità di richiesta, seme, catalogo, modello e versione di Python il risultato è lo stesso.

### Lampade e piante (`decor.py`)

È un secondo passaggio, fatto con regole (il modello non le conosce) quando i mobili sono già al loro posto: non ne sposta né ne fa scartare nessuno.

- Lampade da terra e piante stanno a filo di un muro, lontane 3 cm dai mobili, fuori dallo spazio libero davanti a essi e davanti a porte e finestre. La lampada cerca il posto vicino a divano, poltrona, letto o scrivania; la pianta gli angoli.
- La lampada da tavolo va su comodino, scrivania, cassettiera o mobile TV; la piantina anche su tavolini, tavoli, librerie e basi cucina (non sul lavello). Il mobile deve essere alto al massimo 140 cm.
- Chi non trova posto finisce in `unplaced` con un avviso.

Nell'elenco predefinito sono facoltative: camera 2 lampade da tavolo, 1 pianta, 1 piantina; soggiorno 1 lampada da terra, 1 pianta, 2 piantine; cucina 1 pianta e 1 piantina; studio 1 lampada da tavolo, 1 pianta, 2 piantine.

### Colori e budget

Contrasto con la formula WCAG, soglia 4,5 come nei KPI. **Da decidere**: 4,5 è la soglia WCAG per il testo (3 per la grafica); molti mobili chiari su parete chiara non la superano, quindi oggi il dato è solo informativo. La palette ruota la tinta delle pareti: con pareti quasi bianche le varianti sono quasi uguali. Il budget somma i mobili effettivamente piazzati.

## 8. Il modello (`model.py`, `procthor.py`)

Una rete neurale scritta da zero, solo con la libreria standard. Sostituisce l'idea precedente di usare un modello linguistico già pronto (Ollama), rimossa dal progetto.

### Cosa fa

Riceve un mobile e una posizione possibile e risponde con un numero da 0 a 1: quanto quella posizione somiglia a quelle viste nei dati. **Non inventa posizioni e non sceglie prodotti**: riordina posizioni che rispettano già i vincoli, quindi non può creare sovrapposizioni.

| Parte | Scelta |
|---|---|
| Ingressi | 25 misure della posizione (distanze dai muri, da porte e finestre, dal mobile collegato come il letto per il comodino, dai vicini) più 14 valori per la categoria |
| Rete | 39 ingressi, 24 neuroni con tanh, 1 uscita logistica |
| Addestramento | posizioni vere (1) contro posizioni casuali valide nella stessa stanza (0), 4 finte per ogni vera, ottimizzatore Adam |
| Controllo | circa il 10% delle case non viene usato per addestrare; si misura quante volte la posizione vera batte una finta, per il modello e per le regole (0,5 = a caso) |
| Soglia | una categoria passa al modello solo con almeno 200 esempi, se nel controllo supera le regole e se non è in `RULES_ONLY`; le altre restano alle regole |
| File | `data/model.json`, caricato all'avvio: dopo l'addestramento riavviare il server |

Il confronto con le regole misura la somiglianza ai dati, non la qualità di una stanza intera: servono anche prove a occhio.

### Dataset: ProcTHOR-10K

[ProcTHOR-10K](https://github.com/allenai/procthor-10k) dell'Allen Institute for AI (repository con licenza Apache-2.0): 10.000 case. Le misure dei mobili vengono da `asset-database.json` del progetto [ProcTHOR](https://github.com/allenai/procthor). I due file (53 MB e 1,5 MB), scaricati il 27/11/2026, stanno in `data/procthor.nosync/`; l'impronta SHA-256 di `train.jsonl.gz` coincide con quella dichiarata dal repository (`ee3c4aa1…4587`). Il dataset 3D-FRONT, valutato prima, è stato abbandonato perché richiede un'approvazione.

**Limite principale**: le case sono generate da un programma. Il modello impara le regole di quel programma, non il gusto di un arredatore.

Per rifare tutto:

```bash
.venv.nosync/bin/python -m homegrid prepare
.venv.nosync/bin/python -m homegrid train --epochs 3
```

Conversione (`procthor.py`):

- solo camere, soggiorni e cucine rettangolari con almeno due mobili riconosciuti: 9009 stanze su 28.724;
- `SideTable` diventa comodino solo in camera; dei piani cucina si usano solo quelli dritti;
- **gli armadi non esistono** nel dataset e i tavolini sono troppo pochi (91): restano alle regole;
- il verso delle rotazioni è stato misurato: letti, cassettiere, frigoriferi, librerie, scrivanie e comodini hanno il retro al muro nel 100% dei casi, mobili TV 99%;
- porte e finestre si misurano dal primo punto del muro `wall0`; con la lettura opposta le finestre risulterebbero coperte dai mobili in circa il 70% dei casi;
- ProcTHOR lascia mobili nel raggio di apertura di alcune porte, cosa che HomeGrid vieta: quelle posizioni il modello le vede tra le vere ma il programma non le propone.

### Risultati

Addestramento del 27/11/2026: 3 epoche su 8102 stanze (circa 15 minuti sul Mac di sviluppo), controllo su 907 stanze di case mai viste. Errore medio per epoca: 0,47, 0,42, 0,40.

Quante volte la posizione vera batte una casuale (0,5 = a caso): **modello 0,87, regole 0,53**.

| Categoria | Esempi | Modello | Regole | Decide |
|---|---|---|---|---|
| Base cucina | 416 | 0,86 | 0,58 | regole |
| Cassettiera | 3055 | 0,82 | 0,52 | modello |
| Comodino | 688 | 0,76 | 0,53 | regole |
| Divano | 3091 | 0,88 | 0,58 | modello |
| Frigorifero | 1621 | 0,84 | 0,58 | regole |
| Letto | 2806 | 0,91 | 0,65 | modello |
| Libreria | 1730 | 0,68 | 0,46 | modello |
| Mobile TV | 3008 | 0,84 | 0,61 | modello |
| Poltrona | 1738 | 0,74 | 0,45 | modello |
| Scrivania | 551 | 0,70 | 0,46 | modello |
| Sedia | 4240 | 0,98 | 0,76 | regole |
| Tavolino | 80 | 0,97 | 0,22 | regole |
| Tavolo | 5776 | 0,92 | 0,28 | regole |

Il tavolino resta alle regole perché ha meno di 200 esempi; l'armadio non ha dati. Comodino, sedia, tavolo, base cucina e frigorifero sono esclusi in modo fisso (`RULES_ONLY`), anche se nel controllo il punteggio era alto:

| Categoria | Perché |
|---|---|
| Comodino | nei dati solo 110 su 704 sono vicini a un letto |
| Sedia | sceglieva anche tra posizioni lontane dal tavolo: 540 su 600 al tavolo contro 590 delle regole |
| Tavolo | lo addossava al muro, senza posto per le sedie |
| Base cucina, frigorifero | i piani di ProcTHOR usati sono pezzi lunghi 122–244 cm, le basi IKEA moduli da 20–180 cm da affiancare: nel controllo nessuna base risultava accostata a un'altra |

**Lezione**: il punteggio 0,87 giudica un mobile alla volta e non dice se la stanza nel suo insieme ha senso.

Correzione del 27/11/2026, misurata su 300 stanze con porta e finestra, lati da 300 a 550 cm:

| Misura | Prima (modello) | Dopo |
|---|---|---|
| Sedie piazzate rivolte a tavolo o scrivania e a filo | 540 su 600 | 599 su 599 |
| Lunghezza media delle basi in cucina | 154 cm | 240 cm |
| Basi accostate a un'altra base | 0 su 200 | 400 su 400 |

Nelle cucine piccole (lati 220–300 cm, 100 prove) le 4 basi e il frigorifero entrano sempre, ma in 93 casi la fila è spezzata (va ad angolo o su un altro muro), il tavolo entra solo 53 volte e molte sedie restano fuori. Da 300 a 400 cm la fila è spezzata in 3 casi su 100, oltre in nessuno.

Con la casella dei modelli 3D attiva (340 modelli) i risultati sono quasi uguali: 600 sedie al tavolo su 600, basi tutte accostate; nelle cucine piccole fila spezzata in 92 casi, tavolo piazzato 53 volte e 50 sedie in tutto; da 300 a 400 cm fila spezzata in 2 casi, oltre in nessuno.

Confronto sulle disposizioni complete dopo la correzione (200 stanze casuali, catalogo IKEA, porta e finestra):

| Misura | Regole | Modello |
|---|---|---|
| Errori di validità | 0 | 0 |
| Mobili piazzati | 1316 | 1316 |
| Mobili da muro appoggiati al muro | 948 su 948 | 948 su 948 |
| Mobile TV orientato di fronte al divano | 18 su 54 | 28 su 54 |
| Sedia entro 40 cm da scrivania o tavolo | 272 su 272 | 272 su 272 |
| Comodino entro 40 cm dal letto | 60 su 106 | 58 su 106 |

Che le stanze risultino più gradevoli **non è stato verificato**.

## 9. Verifiche

63 test automatici, superati il 27/11/2026 sul Mac di sviluppo.

Le prove sulle sedie e sulle cucine della sezione 8 sono state ripetute con le misure allargate in base ai modelli 3D: nessun errore di validità, sedie al tavolo 599–600 con le regole e 599 col modello, basi tutte accostate; nelle cucine piccole fila spezzata in 92–93 casi e tavolo piazzato 53 volte; da 300 a 400 cm fila spezzata in 2 casi, oltre in nessuno. La tabella "disposizioni complete" e i tempi qui sotto sono invece precedenti.

| Requisito | Verifica | Risultato |
|---|---|---|
| Nessun mobile sovrapposto, fuori stanza o davanti a porte | stanze casuali con catalogo di prova (anche con aperture) e IKEA | superato |
| Layout in meno di 5 s, stanze normali | 200 stanze IKEA, con e senza modello | al massimo 3,0 s, misurato con il Mac molto carico |
| Layout in meno di 5 s, caso estremo | 30 mobili in 300×300 cm | al massimo 4,4 s, con o senza modello; **con il Mac molto carico si superano i 5 s** (visto fino a 6 s) |
| La rete impara | dati finti con una regola semplice | 0,97 contro 0,53 delle regole |
| Lettore ProcTHOR | casa finta costruita nel test, più i controlli sui dati veri della sezione 8 | superato |
| Contrasto, budget, richieste sbagliate, server, CORS, dati IKEA | test dedicati | superato |

Tutti i test superati con carico normale; due test di velocità falliscono se il Mac è molto occupato.

I risultati sui dati finti dimostrano solo che l'addestramento funziona, **non** la qualità del modello su stanze vere.

Ogni categoria non prevista è stata aggiunta a ogni tipo di stanza, con catalogo IKEA e modello (630 prove, tre misure di stanza): nessun errore, al massimo 0,9 s. Non sempre il mobile in più trova posto; la lampada da tavolo resta fuori se manca un mobile che la regga (13 volte piazzata su 30).

Nel browser sono stati provati: tema chiaro e scuro, schermo da computer e da telefono (nessuno scorrimento orizzontale), le quattro viste, luci serali, visuale dall'alto, foto dei prodotti, camera, soggiorno e cucina, rimescola, aggiunta di un altro tipo di mobile. Non verificato: altri browser, un telefono vero, gradevolezza delle disposizioni, uso da parte di persone esterne (KPI).

## 10. Limiti noti

- Le ante non hanno un verso: la porta riserva sempre un quadrato dentro la stanza.
- Non si controlla che ci sia un passaggio per raggiungere tutto.
- La cucina è fatta di basi (una da lavello, se il catalogo la offre) e frigorifero: niente piano cottura, pensili, angoli veri o piano di lavoro continuo.
- I comodini finiscono spesso lontani dal letto (circa metà dei casi nel confronto della sezione 8) o dallo stesso lato.
- I mobili si scelgono uno per uno, senza controllo dello stile d'insieme.
- Il server è per lo sviluppo: niente HTTPS, accessi o limiti di traffico.

## 11. Prossimi passi suggeriti

1. Provare con persone esterne se le stanze del modello piacciono più di quelle a regole.
2. Decidere la soglia di contrasto.
3. Colore del pavimento.
