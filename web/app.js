// Planner UI: calls the API, draws the plan and lists the chosen products.
// Text that comes from the catalog is only ever set with textContent.
"use strict";

const SVG = "http://www.w3.org/2000/svg";
const ROOMS = { bedroom: "Bedroom", living_room: "Living room", kitchen: "Kitchen", study: "Study" };
const NAMES = {
  bed: "Bed", wardrobe: "Wardrobe", nightstand: "Bedside table", dresser: "Chest of drawers",
  desk: "Desk", chair: "Chair", sofa: "Sofa", armchair: "Armchair",
  tv_unit: "TV bench", coffee_table: "Coffee table", bookcase: "Bookcase",
  kitchen_unit: "Kitchen cabinet", fridge: "Fridge", table: "Table",
  floor_lamp: "Floor lamp", table_lamp: "Table lamp",
  plant: "Plant", small_plant: "Small plant",
};
const DECOR = ["floor_lamp", "table_lamp", "plant", "small_plant"];
const ROUND = ["plant", "small_plant", "floor_lamp", "table_lamp"];
const money = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" });
const euro = (value) => money.format(value);
// IKEA family name ("KLIPPAN"), without the Italian description after the dash
const family = (name) => name.split(" - ")[0].trim();
const WALL_COLOURS = {
  "Chalk": "#f2efe8", "Lilac": "#e6e0f5", "Sage": "#dbe8dc", "Sky": "#dcebf5",
  "Peach": "#f8e1d6", "Rose": "#f5dde6", "Night": "#56607a",
};
const $ = (id) => document.getElementById(id);
const PRESETS = {
  "None": [],
  "Pastel": ["#c8bbf7", "#ffd9c7", "#c6ecdb", "#c9e5f8"],
  "Autumn leaves": ["#d4ae7a", "#c68754", "#721c1c", "#7b9468", "#5e6580"],
  "White and wood": ["#ffffff", "#d4ae7a", "#c68754"],
  "Dark": ["#222222", "#5b3a29", "#5e6580"],
  "Green and natural": ["#7b9468", "#e8dcc2", "#ffffff"],
};
const MAX_COLOURS = 6;
let roomTypes = {};
let last = null; // last answer, used to shuffle positions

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
let categories = []; // categories that have products in the catalog

// one list row: quantity and product choice for a category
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
  quantity.setAttribute("aria-label", `Quantity: ${label}`);
  const refresh = () => row.classList.toggle("off", !Number(quantity.value));
  [[less, -1, "Fewer"], [more, 1, "More"]].forEach(([button, step, word]) => {
    button.type = "button";
    button.setAttribute("aria-label", `${word}: ${label}`);
    button.addEventListener("click", () => {
      quantity.value = Math.min(10, Math.max(0, Number(quantity.value) + step));
      refresh();
    });
  });
  quantity.addEventListener("input", refresh);
  const select = element("select", undefined, row);
  select.setAttribute("aria-label", `Product: ${label}`);
  element("option", "Pick for me", select).value = "";
  items.sort((a, b) => a.price - b.price).forEach((item) => {
    element("option", `${family(item.name)} · ${euro(item.price)} · ${item.width}×${item.depth} cm`, select).value = item.id;
  });
  refresh();
  return row;
}

const WISH_GROUPS = [["Main pieces", false], ["Lamps and plants", true]];

// puts the row in its group; a group shows once it has a row
function placeWish(row) {
  const group = $("wishes").children[Number(DECOR.includes(row.dataset.category))];
  group.append(row);
  group.hidden = false;
}

// offers only categories not already in the list
function showExtras() {
  const shown = new Set([...$("wishes").querySelectorAll(".wish")].map((row) => row.dataset.category));
  const select = $("extra");
  select.replaceChildren();
  element("option", "Another furniture type…", select).value = "";
  WISH_GROUPS.forEach(([title, decor]) => {
    const missing = categories.filter((c) => !shown.has(c) && DECOR.includes(c) === decor);
    if (!missing.length) return;
    const group = element("optgroup", undefined, select);
    group.label = title;
    missing.map((c) => [NAMES[c] || c, c]).sort((a, b) => a[0].localeCompare(b[0], "en"))
      .forEach(([name, c]) => (element("option", name, group).value = c));
  });
  $("add-wish-box").hidden = select.options.length === 1;
}

async function addWish() {
  const category = $("extra").value;
  if (!category) return $("extra").focus();
  const version = wishVersion;
  $("extra").selectedOptions[0].remove(); // so it cannot be added twice
  $("extra").value = "";
  const row = await wishRow(category, 1);
  if (version !== wishVersion) return; // the room type changed meanwhile
  placeWish(row);
  showExtras();
  row.querySelector("input").focus();
}

// the list restarts from the room's default: added categories are dropped
async function showWishes() {
  const version = ++wishVersion;
  const type = $("type").value;
  const rows = await Promise.all(roomTypes[type].map((wish) => wishRow(wish.category, wish.quantity)));
  // if the type changed again meanwhile, this answer is stale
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
      // a hand-added category changes the list only if its quantity is not zero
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
  // unchanged: keep the default list, which knows which furniture is essential
  if (rows.some((row) => row.id || row.changed)) {
    request.items = rows.filter((row) => row.quantity > 0).map(({ category, quantity, id }) =>
      id ? { id, quantity } : { category, quantity });
    if (!request.items.length) throw new Error("Choose at least one piece of furniture.");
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
    status.textContent = "Planning the room…";
    const data = await call("/api/generate", request);
    last = { request, data };
    redraw();
    // the 3D viewer is a separate module: it reads the last answer
    window.lastLayout = data;
    window.dispatchEvent(new Event("layout"));
    describe(data);
    ledger(data);
    status.textContent = `Variant ${data.seed}, planned in ${data.elapsed_ms} ms`;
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
  if (!items.length) throw new Error("There is no furniture to shuffle.");
  // room and openings come from the form, so doors and windows can move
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

const WALL_LABELS = { north: "North (top)", east: "East (right)", south: "South (bottom)", west: "West (left)" };

function addOpening(type, values) {
  const row = element("div", undefined, $("openings"));
  row.className = "opening";
  row.dataset.type = type;
  const head = element("div", undefined, row);
  head.className = "head";
  element("strong", type === "door" ? "Door" : "Window", head);
  const wall = element("select", undefined, head);
  wall.name = "wall";
  wall.setAttribute("aria-label", "Wall");
  Object.entries(WALL_LABELS).forEach(([value, text]) => (element("option", text, wall).value = value));
  wall.value = values.wall;
  const remove = element("button", "Remove", head);
  remove.type = "button";
  remove.className = "btn ghost";
  remove.addEventListener("click", () => row.remove());
  const fields = [["offset", "From corner"], ["width", "Width"]];
  if (type === "window") fields.push(["sill", "Sill"]);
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
  input.setAttribute("aria-label", "Palette colour");
  input.addEventListener("input", () => ($("preset").value = ""));
  const remove = element("button", "×", row);
  remove.type = "button";
  remove.className = "x";
  remove.setAttribute("aria-label", "Remove colour");
  remove.addEventListener("click", () => {
    row.remove();
    $("preset").value = "";
    $("add-colour").disabled = false;
  });
  $("add-colour").disabled = $("swatches").children.length >= MAX_COLOURS;
}

function showPreset() {
  const colours = PRESETS[$("preset").value];
  if (!colours) return; // "custom": keep what is there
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

// box on the plan, in cm from the top-left corner
function block(className, x, y, w, d, scale, parent) {
  const node = element("div", undefined, parent);
  node.className = className;
  Object.assign(node.style, {
    left: `${x * scale}px`, top: `${y * scale}px`, width: `${w * scale}px`, height: `${d * scale}px`,
  });
  return node;
}

function drawOpenings(plan, room, scale) {
  const thick = 9 / scale; // drawn wall thickness, in cm
  room.openings.forEach((o) => {
    const flat = o.wall === "north" || o.wall === "south";
    const far = o.wall === "south" || o.wall === "east";
    const length = flat ? room.depth : room.width;
    if (o.kind === "door") {
      // dashed square: the space the door needs to open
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
  // fits the column, at most 600 px tall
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
    node.dataset.back = p.rotation; // thick side: the back of the piece
    node.title = `${index + 1}. ${family(p.item.name)} (${p.item.width}×${p.item.depth} cm)`;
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
  return box;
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
    // photos stay on the IKEA site; if they fail, the colour shows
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
  element("span", family(item.name), body).className = "title";
  element("span", `${item.width} × ${item.depth} × ${item.height} cm`, body).className = "detail";
  const badges = element("div", undefined, body);
  badges.className = "badges";
  const colour = element("span", undefined, badges);
  colour.className = "badge";
  element("i", undefined, colour).style.background = item.color;
  colour.append(item.color + (item.color_estimated ? " (estimated)" : ""));
  const ratio = element("span", `Contrast ${contrast.ratio}:1`, badges);
  ratio.className = `badge ${contrast.passes ? "ok" : "ko"}`;
  ratio.title = "Contrast between the product and the wall colour";
  if (chosen) {
    element("span", contrast.in_palette ? "In palette" : "Off palette", badges)
      .className = `badge ${contrast.in_palette ? "ok" : "ko"}`;
  }
  const foot = element("div", undefined, body);
  foot.className = "foot";
  element("span", euro(item.price), foot).className = "price";
  if (item.url) {
    const link = element("a", "View on IKEA", foot);
    link.className = "go";
    Object.assign(link, { href: item.url, target: "_blank", rel: "noopener noreferrer" });
  }
}

let ledgerTimers = [];

// Ledger reveal: each product is added to the budget one by one and lights up on the plan.
function ledger(data) {
  ledgerTimers.forEach(clearTimeout);
  ledgerTimers = [];
  const cards = [...$("result").querySelectorAll(".product")];
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || !cards.length) return;
  const pieces = [...$("room").querySelectorAll(".item")];
  const total = $("stats").querySelector(".stat b");
  const meter = $("stats").querySelector(".meter i");
  const max = data.budget.max_total;
  const step = Math.min(110, 1200 / cards.length); // long lists finish in about 1.2 s
  let sum = 0;
  document.body.classList.add("ledger");
  cards.forEach((card) => card.classList.remove("in"));
  pieces.forEach((piece) => piece.classList.remove("in"));
  total.textContent = euro(0);
  if (meter) meter.style.transform = "scaleX(0)";
  void document.body.offsetWidth;
  data.placements.forEach((p, i) => ledgerTimers.push(setTimeout(() => {
    sum += p.item.price;
    total.textContent = euro(Math.round(sum * 100) / 100);
    if (meter) meter.style.transform = `scaleX(${Math.min(1, sum / max)})`;
    [cards[i], pieces[i]].forEach((node) => node && node.classList.add("in", "lit"));
    ledgerTimers.push(setTimeout(() => [cards[i], pieces[i]].forEach((node) => node && node.classList.remove("lit")), 380));
  }, 120 + i * step)));
  ledgerTimers.push(setTimeout(() => {
    total.textContent = euro(data.budget.total);
    document.body.classList.remove("ledger");
  }, 120 + cards.length * step + 400));
}

function describe(data) {
  const box = $("result");
  box.replaceChildren();
  const { budget, colors, model, placements } = data;
  const decor = placements.filter((p) => DECOR.includes(p.item.category)).length;
  $("stats").replaceChildren();
  const spend = stat(euro(budget.total), budget.max_total === null
    ? "total spend" : `of ${euro(budget.max_total)} budget`);
  if (budget.max_total) {
    const meter = element("div", undefined, spend);
    meter.className = budget.ok ? "meter" : "meter over";
    element("i", undefined, meter).style.transform = `scaleX(${Math.min(1, budget.total / budget.max_total)})`;
  }
  stat(placements.length - decor, "pieces of furniture");
  stat(decor, "lamps and plants");
  stat(model.used ? "Model" : "Rules", "placed the furniture");

  const notices = element("div", undefined, box);
  notices.className = "notices";
  const notice = (text, bad) => (element("p", text, notices).className = bad ? "notice bad" : "notice");
  if (!budget.ok) notice("Over budget.", true);
  data.unplaced.forEach((i) => notice(`Does not fit: ${family(i.name)}`, true));
  data.skipped.forEach((s) => notice(`Skipped: ${NAMES[s.category] || s.category} (${s.reason})`));
  const sizes = data.warnings.filter((w) => / takes .* its 3D model is larger/.test(w));
  data.warnings.filter((w) => !sizes.includes(w))
    .forEach((w) => notice(w.charAt(0).toUpperCase() + w.slice(1)));
  if (sizes.length) {
    // technical detail: grouped in one expandable item
    const group = element("details", undefined, notices);
    group.className = "notice";
    element("summary", `${sizes.length} products take more space than the catalog says`, group);
    const list = element("ul", undefined, group);
    sizes.forEach((w) => element("li", w, list));
  }

  element("h2", "Chosen products", box);
  const cards = element("div", undefined, box);
  cards.className = "cards";
  const chosen = colors.chosen.length > 0;
  placements.forEach((p, index) =>
    productCard(p, index, colors.items.find((c) => c.id === p.item.id), chosen, cards));

  element("h2", "Colours that go with the walls", box);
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
  redraw(); // the plan can only be measured while visible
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
    ? `${info.items} IKEA Italia products, copied ${info.fetched}. Check prices and stock on ikea.com.`
    : `Sample catalog: ${info.items} made-up products, not real IKEA items.`;
  $("model").disabled = !info.model;
  $("model").checked = Boolean(info.model);
  if (!info.model) $("model-text").append(" (not trained yet)");
  $("prefer-models").disabled = !info.models3d;
  $("prefer-models").checked = Boolean(info.models3d);
  $("prefer-text").append(info.models3d ? ` (${info.models3d} available)` : " (none downloaded)");
  categories = info.categories;
  roomTypes = await call("/api/room-types");
  Object.keys(roomTypes).forEach((type) => (element("option", ROOMS[type] || type, $("type")).value = type));
  ["", ...Object.keys(PRESETS)].forEach((name) => {
    const option = element("option", name || "Custom", $("preset"));
    option.value = name;
    option.hidden = !name;
  });
  $("preset").value = "None";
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
