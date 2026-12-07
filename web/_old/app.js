// Interfaccia: chiama l'API, disegna la pianta e mostra i prodotti scelti.
// I testi arrivati dal catalogo si inseriscono solo con textContent.
"use strict";

const SVG = "http://www.w3.org/2000/svg";
const ROOMS = { bedroom: "Camera da letto", living_room: "Soggiorno", kitchen: "Cucina", study: "Studio" };
const NAMES = {
  bed: "Letto", wardrobe: "Armadio", nightstand: "Comodino", dresser: "Cassettiera",
  desk: "Scrivania", chair: "Sedia", sofa: "Divano", armchair: "Poltrona",
  tv_unit: "Mobile TV", coffee_table: "Tavolino", bookcase: "Libreria",
  kitchen_unit: "Base cucina", fridge: "Frigorifero", table: "Tavolo",
  floor_lamp: "Lampada da terra", table_lamp: "Lampada da tavolo",
  plant: "Pianta", small_plant: "Piantina",
};
const DECOR = ["floor_lamp", "table_lamp", "plant", "small_plant"];
const ROUND = ["plant", "small_plant", "floor_lamp", "table_lamp"];
const euro = (value) => `${value.toLocaleString("it-IT", { maximumFractionDigits: 2 })} €`;
const WALL_COLOURS = {
  "Panna": "#f2efe8", "Lilla": "#e6e0f5", "Salvia": "#dbe8dc", "Cielo": "#dcebf5",
  "Pesca": "#f8e1d6", "Rosa": "#f5dde6", "Notte": "#56607a",
};
const $ = (id) => document.getElementById(id);
const PRESETS = {
  "Nessuna": [],
  "Pastello": ["#c8bbf7", "#ffd9c7", "#c6ecdb", "#c9e5f8"],
  "Autumn Leaves": ["#d4ae7a", "#c68754", "#721c1c", "#7b9468", "#5e6580"],
  "Bianco e legno": ["#ffffff", "#d4ae7a", "#c68754"],
  "Scuri": ["#222222", "#5b3a29", "#5e6580"],
  "Verde e naturale": ["#7b9468", "#e8dcc2", "#ffffff"],
};
const MAX_COLOURS = 6;
let roomTypes = {};
let last = null; // ultima risposta, per rimescolare le posizioni

function element(tag, text, parent) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

async function call(url, body) {
  const options = body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

let wishVersion = 0;
let categories = []; // quelle che hanno prodotti nel catalogo

// una riga dell'elenco: quantità e scelta del prodotto di una categoria
async function wishRow(category, amount) {
  const { items } = await call(`/api/catalog?category=${category}`);
  const row = document.createElement("div");
  row.className = "wish";
  row.dataset.category = category;
  const label = NAMES[category] || category;
  element("span", label, row).className = "name";
  const stepper = element("div", undefined, row);
  stepper.className = "stepper";
  const less = element("button", "−", stepper);
  const quantity = element("input", undefined, stepper);
  const more = element("button", "+", stepper);
  Object.assign(quantity, { type: "number", min: 0, max: 10, value: amount });
  quantity.setAttribute("aria-label", `quantità: ${label}`);
  const refresh = () => row.classList.toggle("off", !Number(quantity.value));
  [[less, -1, "meno"], [more, 1, "più"]].forEach(([button, step, word]) => {
    button.type = "button";
    button.setAttribute("aria-label", `${word}: ${label}`);
    button.addEventListener("click", () => {
      quantity.value = Math.min(10, Math.max(0, Number(quantity.value) + step));
      refresh();
    });
  });
  quantity.addEventListener("input", refresh);
  const select = element("select", undefined, row);
  select.setAttribute("aria-label", `prodotto: ${label}`);
  element("option", "Scelta automatica", select).value = "";
  items.sort((a, b) => a.price - b.price).forEach((item) => {
    element("option", `${euro(item.price)} · ${item.width}×${item.depth} · ${item.name}`, select).value = item.id;
  });
  refresh();
  return row;
}

const WISH_GROUPS = [["Mobili", false], ["Luci e piante", true]];

// mette la riga nel suo gruppo; il gruppo compare quando ha almeno una riga
function placeWish(row) {
  const group = $("wishes").children[Number(DECOR.includes(row.dataset.category))];
  group.append(row);
  group.hidden = false;
}

// propone solo le categorie che non sono già nell'elenco
function showExtras() {
  const shown = new Set([...$("wishes").querySelectorAll(".wish")].map((row) => row.dataset.category));
  const select = $("extra");
  select.replaceChildren();
  element("option", "Altro tipo di mobile…", select).value = "";
  WISH_GROUPS.forEach(([title, decor]) => {
    const missing = categories.filter((c) => !shown.has(c) && DECOR.includes(c) === decor);
    if (!missing.length) return;
    const group = element("optgroup", undefined, select);
    group.label = title;
    missing.map((c) => [NAMES[c] || c, c]).sort((a, b) => a[0].localeCompare(b[0], "it"))
      .forEach(([name, c]) => (element("option", name, group).value = c));
  });
  $("add-wish-box").hidden = select.options.length === 1;
}

async function addWish() {
  const category = $("extra").value;
  if (!category) return $("extra").focus();
  const version = wishVersion;
  $("extra").selectedOptions[0].remove(); // così non si può aggiungere due volte
  $("extra").value = "";
  const row = await wishRow(category, 1);
  if (version !== wishVersion) return; // nel frattempo è cambiato il tipo di stanza
  placeWish(row);
  showExtras();
  row.querySelector("input").focus();
}

// l'elenco riparte da quello predefinito della stanza: le categorie aggiunte si perdono
async function showWishes() {
  const version = ++wishVersion;
  const type = $("type").value;
  const rows = await Promise.all(roomTypes[type].map((wish) => wishRow(wish.category, wish.quantity)));
  // se nel frattempo il tipo è cambiato di nuovo, questa risposta è vecchia
  if (version !== wishVersion) return;
  $("wishes").replaceChildren(...WISH_GROUPS.map(([title]) => {
    const group = document.createElement("div");
    group.hidden = true;
    element("p", title, group).className = "group";
    return group;
  }));
  rows.forEach(placeWish);
  showExtras();
}

function buildRequest() {
  const number = (id) => ($(id).value === "" ? null : Number($(id).value));
  const defaults = roomTypes[$("type").value];
  const rows = [...$("wishes").querySelectorAll(".wish")].map((row) => {
    const quantity = Number(row.querySelector("input").value);
    const usual = defaults.find((wish) => wish.category === row.dataset.category);
    return {
      category: row.dataset.category, quantity, id: row.querySelector("select").value,
      // una categoria aggiunta a mano cambia l'elenco solo se la sua quantità non è zero
      changed: quantity !== (usual ? usual.quantity : 0),
    };
  });
  const request = {
    room: {
      width: number("width"), depth: number("depth"), type: $("type").value,
      wall_color: $("wall").value, openings: readOpenings(),
    },
    budget: { total: number("total"), per_item: number("per-item") },
    palette: readPalette(),
    use_model: $("model").checked,
    prefer_models: $("prefer-models").checked,
  };
  // senza modifiche si lascia l'elenco predefinito, che sa quali mobili sono indispensabili
  if (rows.some((row) => row.id || row.changed)) {
    request.items = rows.filter((row) => row.quantity > 0).map(({ category, quantity, id }) =>
      id ? { id, quantity } : { category, quantity });
    if (!request.items.length) throw new Error("Scegli almeno un mobile.");
  }
  return request;
}

async function generate(makeRequest) {
  const status = $("status");
  const buttons = $("form").querySelectorAll("button");
  buttons.forEach((b) => (b.disabled = true));
  status.className = "status";
  document.body.classList.add("busy");
  try {
    const request = makeRequest();
    status.textContent = "Sto arredando...";
    const data = await call("/api/generate", request);
    last = { request, data };
    redraw();
    // il visualizzatore è un modulo caricato a parte: legge l'ultima risposta
    window.lastLayout = data;
    window.dispatchEvent(new Event("layout"));
    describe(data);
    status.textContent = `Variante n. ${data.seed}, calcolata in ${data.elapsed_ms} ms`;
  } catch (error) {
    status.className = "status error";
    status.textContent = error.message;
  } finally {
    document.body.classList.remove("busy");
    buttons.forEach((b) => (b.disabled = false));
    $("add-colour").disabled = $("swatches").children.length >= MAX_COLOURS;
    $("shuffle").disabled = !last;
  }
}

function shuffle() {
  const { request, data } = last;
  const counts = {};
  [...data.placements.map((p) => p.item), ...data.unplaced].forEach((item) => {
    counts[item.id] = (counts[item.id] || 0) + 1;
  });
  const items = Object.entries(counts).map(([id, quantity]) => ({ id, quantity }));
  if (!items.length) throw new Error("Non ci sono mobili da rimescolare.");
  // stanza e aperture sono quelle del modulo, così si possono spostare porte e finestre
  const { room, budget, palette } = buildRequest();
  return { room: { ...room, type: request.room.type }, budget, palette, items, use_model: $("model").checked };
}

function shape(tag, attributes, parent) {
  const node = document.createElementNS(SVG, tag);
  Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
  parent.append(node);
  return node;
}

function readableOn(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return r * 0.299 + g * 0.587 + b * 0.114 > 140 ? "#000" : "#fff";
}

const WALL_LABELS = { north: "Nord (in alto)", east: "Est (a destra)", south: "Sud (in basso)", west: "Ovest (a sinistra)" };

function addOpening(type, values) {
  const row = element("div", undefined, $("openings"));
  row.className = "opening";
  row.dataset.type = type;
  const head = element("div", undefined, row);
  head.className = "head";
  element("strong", type === "door" ? "Porta" : "Finestra", head);
  const wall = element("select", undefined, head);
  wall.name = "wall";
  wall.setAttribute("aria-label", "muro");
  Object.entries(WALL_LABELS).forEach(([value, text]) => (element("option", text, wall).value = value));
  wall.value = values.wall;
  const remove = element("button", "Togli", head);
  remove.type = "button";
  remove.className = "soft small";
  remove.addEventListener("click", () => row.remove());
  const fields = [["offset", "Da angolo"], ["width", "Larghezza"]];
  if (type === "window") fields.push(["sill", "Davanzale"]);
  fields.forEach(([name, text]) => {
    const label = element("label", text, row);
    label.className = "field";
    const input = element("input", undefined, label);
    Object.assign(input, { type: "number", name, min: 0, value: values[name] });
  });
}

function addColour(value) {
  const row = element("span", undefined, $("swatches"));
  row.className = "colour";
  const input = element("input", undefined, row);
  Object.assign(input, { type: "color", value });
  input.setAttribute("aria-label", "colore della palette");
  input.addEventListener("input", () => ($("preset").value = ""));
  const remove = element("button", "×", row);
  remove.type = "button";
  remove.className = "soft small";
  remove.setAttribute("aria-label", "togli colore");
  remove.addEventListener("click", () => {
    row.remove();
    $("preset").value = "";
    $("add-colour").disabled = false;
  });
  $("add-colour").disabled = $("swatches").children.length >= MAX_COLOURS;
}

function showPreset() {
  const colours = PRESETS[$("preset").value];
  if (!colours) return; // "personalizzata": si tiene quello che c'è
  $("swatches").replaceChildren();
  $("add-colour").disabled = false;
  colours.forEach(addColour);
}

const readPalette = () => [...$("swatches").querySelectorAll("input")].map((input) => input.value);

function readOpenings() {
  return [...$("openings").children].map((row) => {
    const opening = { type: row.dataset.type, wall: row.querySelector("select").value };
    row.querySelectorAll("input").forEach((input) => {
      opening[input.name] = input.value === "" ? null : Number(input.value);
    });
    return opening;
  });
}

// riquadro nella pianta, in centimetri dall'angolo in alto a sinistra
function block(className, x, y, w, d, scale, parent) {
  const node = element("div", undefined, parent);
  node.className = className;
  Object.assign(node.style, {
    left: `${x * scale}px`, top: `${y * scale}px`, width: `${w * scale}px`, height: `${d * scale}px`,
  });
  return node;
}

function drawOpenings(plan, room, scale) {
  const thick = 9 / scale; // spessore del muro disegnato, in cm
  room.openings.forEach((o) => {
    const flat = o.wall === "north" || o.wall === "south";
    const far = o.wall === "south" || o.wall === "east";
    const length = flat ? room.depth : room.width;
    if (o.kind === "door") {
      // quadrato tratteggiato: lo spazio che serve per aprire la porta
      const inward = far ? length - o.width : 0;
      block("swing", flat ? o.offset : inward, flat ? inward : o.offset, o.width, o.width, scale, plan);
    }
    const edge = far ? length : -thick;
    block(o.kind, flat ? o.offset : edge, flat ? edge : o.offset,
      flat ? o.width : thick, flat ? thick : o.width, scale, plan);
  });
}

function draw({ room, placements }) {
  const plan = $("room");
  // entra nella colonna e non supera i 600 px di altezza
  const space = Math.max(plan.parentElement.clientWidth - 26, 200);
  const scale = Math.min(space / room.width, 600 / room.depth);
  Object.assign(plan.style, {
    width: `${room.width * scale + 18}px`, height: `${room.depth * scale + 18}px`,
  });
  plan.style.setProperty("--wall", room.wall_color);
  plan.replaceChildren();
  drawOpenings(plan, room, scale);
  placements.forEach((p, index) => {
    const category = p.item.category;
    const extra = (p.support === null ? "" : " on-top") + (ROUND.includes(category) ? " round" : "");
    const node = block(`item ${category}${extra}`, p.x, p.y, p.footprint_width, p.footprint_depth, scale, plan);
    node.dataset.back = p.rotation; // lato spesso: il retro del mobile
    node.title = `${index + 1}. ${p.item.name} (${p.item.width}×${p.item.depth} cm)`;
    node.textContent = index + 1;
  });
}

function redraw() {
  if (!last) return;
  draw(last.data);
  drawIso(last.data);
  drawWalls(last.data);
}

function stat(value, label) {
  const box = element("div", undefined, $("stats"));
  box.className = "stat";
  element("b", value, box);
  element("span", label, box);
}

function productCard(p, index, contrast, chosen, parent) {
  const item = p.item;
  const card = element("article", undefined, parent);
  card.className = "product";
  const picture = element("div", undefined, card);
  picture.className = "picture";
  picture.style.setProperty("--own", item.color);
  element("span", index + 1, picture).className = "number";
  if (item.image) {
    // le foto restano sul sito IKEA; se non arrivano si mostra il colore
    const image = element("img", undefined, picture);
    Object.assign(image, { alt: "", loading: "lazy", referrerPolicy: "no-referrer" });
    image.addEventListener("error", () => {
      image.remove();
      picture.classList.add("empty");
    });
    image.src = item.image;
  } else {
    picture.classList.add("empty");
  }
  const body = element("div", undefined, card);
  body.className = "body";
  element("span", NAMES[item.category] || item.category, body).className = "kind";
  element("span", item.name, body).className = "title";
  element("span", `${item.width} × ${item.depth} × ${item.height} cm`, body).className = "detail";
  const badges = element("div", undefined, body);
  badges.className = "badges";
  const colour = element("span", undefined, badges);
  colour.className = "badge";
  element("i", undefined, colour).style.background = item.color;
  colour.append(item.color + (item.color_estimated ? " (stimato)" : ""));
  const ratio = element("span", `Contrasto ${contrast.ratio} ${contrast.passes ? "✓" : "✗"}`, badges);
  ratio.className = `badge ${contrast.passes ? "ok" : "ko"}`;
  ratio.title = "Contrasto tra il prodotto e il colore delle pareti";
  if (chosen) {
    element("span", contrast.in_palette ? "In palette" : "Fuori palette", badges)
      .className = `badge ${contrast.in_palette ? "ok" : "ko"}`;
  }
  const foot = element("div", undefined, body);
  foot.className = "foot";
  element("span", euro(item.price), foot).className = "price";
  if (item.url) {
    const link = element("a", "Vedi su IKEA", foot);
    link.className = "go";
    Object.assign(link, { href: item.url, target: "_blank", rel: "noopener noreferrer" });
  }
}

function describe(data) {
  const box = $("result");
  box.replaceChildren();
  const { budget, colors, model, placements } = data;
  const decor = placements.filter((p) => DECOR.includes(p.item.category)).length;
  $("stats").replaceChildren();
  stat(euro(budget.total), budget.max_total === null
    ? "spesa totale" : `su ${euro(budget.max_total)} di budget`);
  stat(placements.length - decor, "mobili nella stanza");
  stat(decor, "luci e piante");
  stat(model.used ? "Modello" : "Regole", "chi ha scelto le posizioni");

  const notices = element("div", undefined, box);
  notices.className = "notices";
  const notice = (text, bad) => (element("p", text, notices).className = bad ? "notice bad" : "notice");
  if (!budget.ok) notice("Budget superato.", true);
  data.unplaced.forEach((i) => notice(`Non entra: ${i.name}`, true));
  data.skipped.forEach((s) => notice(`Saltato: ${NAMES[s.category] || s.category} (${s.reason})`));
  const sizes = data.warnings.filter((w) => w.startsWith("spazio calcolato"));
  data.warnings.filter((w) => !sizes.includes(w))
    .forEach((w) => notice(w.charAt(0).toUpperCase() + w.slice(1)));
  if (sizes.length) {
    // dettaglio tecnico: raccolto in una sola voce che si apre
    const group = element("details", undefined, notices);
    group.className = "notice";
    element("summary", `${sizes.length} prodotti occupano più spazio di quanto dice il catalogo`, group);
    const list = element("ul", undefined, group);
    sizes.forEach((w) => element("li", w.slice(w.indexOf(": ") + 2), list));
  }

  element("h2", "I prodotti scelti", box);
  const cards = element("div", undefined, box);
  cards.className = "cards";
  const chosen = colors.chosen.length > 0;
  placements.forEach((p, index) =>
    productCard(p, index, colors.items.find((c) => c.id === p.item.id), chosen, cards));

  element("h2", "Colori abbinabili alle pareti", box);
  const line = element("div", undefined, box);
  line.className = "pairs";
  [...colors.palette.complementary, ...colors.palette.analogous, ...colors.palette.triadic].forEach((color) => {
    const chip = element("span", undefined, line);
    chip.className = "chip";
    element("i", undefined, chip).style.background = color;
    chip.append(color);
  });
}

function showTab(name) {
  document.querySelectorAll("[data-tab]").forEach((tab) =>
    tab.setAttribute("aria-selected", String(tab.dataset.tab === name)));
  document.querySelectorAll("[data-view]").forEach((view) => (view.hidden = view.dataset.view !== name));
  document.querySelectorAll("[data-for]").forEach((tools) => (tools.hidden = tools.dataset.for !== name));
  redraw(); // la pianta si misura solo quando è visibile
}

function showTheme() {
  const dark = document.documentElement.dataset.theme === "dark";
  $("theme").setAttribute("aria-pressed", String(dark));
  $("theme-text").textContent = dark ? "Tema chiaro" : "Tema scuro";
}

function press(box, value) {
  box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === value)));
}

function choices() {
  Object.keys(roomTypes).forEach((type) => {
    const pill = element("button", ROOMS[type] || type, $("types"));
    pill.type = "button";
    pill.dataset.value = type;
    pill.addEventListener("click", () => {
      $("type").value = type;
      $("type").dispatchEvent(new Event("change"));
    });
  });
  press($("types"), $("type").value);
  Object.entries(WALL_COLOURS).forEach(([name, value]) => {
    const dot = element("button", undefined, $("wall-presets"));
    dot.type = "button";
    dot.dataset.value = value;
    dot.style.background = value;
    dot.title = name;
    dot.setAttribute("aria-label", name);
    dot.addEventListener("click", () => {
      $("wall").value = value;
      press($("wall-presets"), value);
    });
  });
  press($("wall-presets"), $("wall").value);
}

async function start() {
  const info = await call("/api/info");
  $("info").textContent = info.catalog === "ikea"
    ? `${info.items} prodotti IKEA Italia del ${info.fetched}. Verifica prezzi e disponibilità sul sito.`
    : `ATTENZIONE: catalogo di prova con ${info.items} mobili inventati.`;
  $("model").disabled = !info.model;
  $("model").checked = Boolean(info.model);
  if (!info.model) $("model-text").append(" (non ancora addestrato)");
  $("prefer-models").disabled = !info.models3d;
  $("prefer-models").checked = Boolean(info.models3d);
  $("prefer-text").append(info.models3d ? ` (${info.models3d} disponibili)` : " (nessuno scaricato)");
  categories = info.categories;
  roomTypes = await call("/api/room-types");
  Object.keys(roomTypes).forEach((type) => (element("option", ROOMS[type] || type, $("type")).value = type));
  ["", ...Object.keys(PRESETS)].forEach((name) => {
    const option = element("option", name || "Personalizzata", $("preset"));
    option.value = name;
    option.hidden = !name;
  });
  $("preset").value = "Nessuna";
  choices();
  addOpening("door", { wall: "south", offset: 20, width: 90 });
  addOpening("window", { wall: "north", offset: 140, width: 120, sill: 90 });
  await showWishes();
  await generate(buildRequest);
}

function report(error) {
  $("status").className = "status error";
  $("status").textContent = error.message;
}

$("type").addEventListener("change", () => {
  press($("types"), $("type").value);
  showWishes().catch(report);
});
$("wall").addEventListener("input", () => press($("wall-presets"), $("wall").value));
document.querySelectorAll("[data-tab]").forEach((tab) =>
  tab.addEventListener("click", () => showTab(tab.dataset.tab)));
$("theme").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("homegrid-theme", next); } catch { /* vale solo per questa visita */ }
  showTheme();
  window.dispatchEvent(new Event("theme"));
});
showTheme();
$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  generate(buildRequest);
});
$("shuffle").addEventListener("click", () => generate(shuffle));
window.addEventListener("resize", redraw);
$("preset").addEventListener("change", showPreset);
$("add-wish").addEventListener("click", () => addWish().catch(report));
$("add-colour").addEventListener("click", () => {
  addColour("#c68754");
  $("preset").value = "";
});
$("add-door").addEventListener("click", () => addOpening("door", { wall: "west", offset: 20, width: 90 }));
$("add-window").addEventListener("click", () => addOpening("window", { wall: "east", offset: 100, width: 120, sill: 90 }));
$("turn").addEventListener("click", () => {
  turns = (turns + 1) % 4;
  if (last) drawIso(last.data);
});
start().catch(report);
