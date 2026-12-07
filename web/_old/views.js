// Vista 3D (assonometria) e prospetti delle quattro pareti, disegnati in SVG.
// Usa shape() ed element() definite in app.js.
"use strict";

const CEILING = 270; // altezza della stanza usata solo per il disegno (cm)
const NEXT_WALL = { north: "east", east: "south", south: "west", west: "north" };
// colori presi dal tema: nello SVG le variabili CSS seguono il cambio da sole
const OPENING_COLOUR = { door: "var(--door)", window: "var(--window)" };
const DECOR_COLOUR = { floor_lamp: "#f6d777", table_lamp: "#f6d777", plant: "#6fbd8c", small_plant: "#6fbd8c" };
let turns = 0; // quarti di giro della vista 3D

function shade(hex, factor) {
  const channels = [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * factor));
  return `rgb(${channels.join(",")})`;
}

// ruota stanza, mobili e aperture di 90 gradi in senso orario
function rotate(scene) {
  const { width, depth } = scene;
  return {
    width: depth,
    depth: width,
    boxes: scene.boxes.map((b) => ({ ...b, x: depth - b.y - b.d, y: b.x, w: b.d, d: b.w })),
    openings: scene.openings.map((o) => ({
      ...o,
      wall: NEXT_WALL[o.wall],
      offset: o.wall === "east" || o.wall === "west" ? depth - o.offset - o.width : o.offset,
    })),
  };
}

// Dal più lontano al più vicino. Le basi non si sovrappongono: A va disegnato
// prima di B se sta tutto "dietro" lungo x oppure lungo y.
function paintOrder(boxes) {
  const behind = (a, b) => a.x + a.w <= b.x + 0.001 || a.y + a.d <= b.y + 0.001;
  const left = [...boxes];
  const ordered = [];
  while (left.length) {
    let index = left.findIndex((a) => left.every((b) => a === b || behind(a, b) || !behind(b, a)));
    if (index < 0) index = 0;
    ordered.push(...left.splice(index, 1));
  }
  return ordered;
}

function drawIso({ room, placements }) {
  let scene = {
    width: room.width,
    depth: room.depth,
    openings: room.openings,
    boxes: placements.map((p, index) => ({
      x: p.x, y: p.y, w: p.footprint_width, d: p.footprint_depth, z: p.elevation, support: p.support,
      h: p.item.height, colour: DECOR_COLOUR[p.item.category] || p.item.color,
      name: p.item.name, number: index + 1,
    })),
  };
  for (let i = 0; i < turns; i += 1) scene = rotate(scene);

  const cos = Math.cos(Math.PI / 6);
  const point = (x, y, z) => `${(x - y) * cos},${(x + y) / 2 - z}`;
  const side = (hex, factor) => (hex.startsWith("#") ? shade(hex, factor) : hex);
  const svg = $("iso");
  svg.replaceChildren();
  const polygon = (points, fill, parent = svg) =>
    shape("polygon", {
      points: points.map((p) => point(...p)).join(" "), fill, stroke: "var(--ink)",
      "stroke-width": 1, "stroke-linejoin": "round",
    }, parent);

  const { width: W, depth: D } = scene;
  const top = Math.max(CEILING, ...scene.boxes.map((b) => b.z + b.h));
  svg.setAttribute("viewBox", `${-D * cos - 10} ${-top - 10} ${(W + D) * cos + 20} ${(W + D) / 2 + top + 20}`);
  polygon([[0, 0, 0], [W, 0, 0], [W, D, 0], [0, D, 0]], "var(--floor)");
  // si vedono solo i due muri in fondo
  polygon([[0, 0, 0], [W, 0, 0], [W, 0, CEILING], [0, 0, CEILING]], room.wall_color);
  polygon([[0, 0, 0], [0, D, 0], [0, D, CEILING], [0, 0, CEILING]], shade(room.wall_color, 0.88));
  scene.openings.forEach((o) => {
    if (o.wall !== "north" && o.wall !== "west") return;
    const at = (u, z) => (o.wall === "north" ? [u, 0, z] : [0, u, z]);
    const high = o.sill + o.height;
    polygon([at(o.offset, o.sill), at(o.offset + o.width, o.sill), at(o.offset + o.width, high), at(o.offset, high)], OPENING_COLOUR[o.kind]);
  });
  const paint = (b) => {
    const group = shape("g", {}, svg);
    shape("title", {}, group).textContent = `${b.number}. ${b.name}`;
    const [x2, y2] = [b.x + b.w, b.y + b.d];
    const [low, high] = [b.z, b.z + b.h];
    polygon([[b.x, y2, low], [x2, y2, low], [x2, y2, high], [b.x, y2, high]], side(b.colour, 0.86), group);
    polygon([[x2, b.y, low], [x2, y2, low], [x2, y2, high], [x2, b.y, high]], side(b.colour, 0.72), group);
    polygon([[b.x, b.y, high], [x2, b.y, high], [x2, y2, high], [b.x, y2, high]], b.colour, group);
    const [tx, ty] = point(b.x + b.w / 2, b.y + b.d / 2, high).split(",");
    shape("text", {
      x: tx, y: ty, "font-size": Math.max(W, D) / 35, "font-weight": 700, "text-anchor": "middle",
      "dominant-baseline": "middle", fill: readableOn(b.colour),
    }, group).textContent = b.number;
  };
  // ciò che è appoggiato si disegna subito dopo il mobile che lo regge
  paintOrder(scene.boxes.filter((b) => b.support === null)).forEach((b) => {
    paint(b);
    paintOrder(scene.boxes.filter((c) => c.support === b.number - 1)).forEach(paint);
  });
}

// Parete vista da dentro la stanza: u cresce verso destra di chi guarda.
function elevation(wall, room, placements) {
  const flat = wall === "north" || wall === "south";
  const length = flat ? room.width : room.depth;
  const mirrored = wall === "south" || wall === "west";
  const u = (start, size) => (mirrored ? length - start - size : start);
  const distance = (p) => ({
    north: p.y,
    south: room.depth - p.y - p.footprint_depth,
    west: p.x,
    east: room.width - p.x - p.footprint_width,
  })[wall];

  const figure = element("figure", undefined, $("walls"));
  element("figcaption", `Parete ${WALL_LABELS[wall]}, ${length} cm`, figure);
  const svg = document.createElementNS(SVG, "svg");
  figure.append(svg);
  // sul muro compare ciò che vi è appoggiato e quello che ci sta sopra
  const against = (p) => (p.support === null ? distance(p) < 1 : against(placements[p.support]));
  const items = placements
    .map((p, index) => ({ p, number: index + 1 }))
    .filter(({ p }) => against(p));
  const top = Math.max(CEILING, ...items.map(({ p }) => p.elevation + p.item.height));
  svg.setAttribute("viewBox", `-6 -6 ${length + 12} ${top + 12}`);
  const rect = (x, bottom, w, h, fill, parent = svg) =>
    shape("rect", { x, y: top - bottom - h, width: w, height: h, rx: 4, fill, stroke: "var(--ink)", "stroke-width": 1.2 }, parent);

  rect(0, 0, length, CEILING, room.wall_color);
  room.openings.filter((o) => o.wall === wall).forEach((o) =>
    rect(u(o.offset, o.width), o.sill, o.width, o.height, OPENING_COLOUR[o.kind]));
  items.forEach(({ p, number }) => {
    const start = flat ? p.x : p.y;
    const size = flat ? p.footprint_width : p.footprint_depth;
    const group = shape("g", {}, svg);
    shape("title", {}, group).textContent = `${number}. ${p.item.name}, alto ${p.item.height} cm`;
    const colour = DECOR_COLOUR[p.item.category] || p.item.color;
    rect(u(start, size), p.elevation, size, p.item.height, colour, group);
    shape("text", {
      x: u(start, size) + size / 2, y: top - p.elevation - p.item.height / 2, "font-size": length / 25,
      "font-weight": 700, "text-anchor": "middle", "dominant-baseline": "middle", fill: readableOn(colour),
    }, group).textContent = number;
  });
}

function drawWalls({ room, placements }) {
  $("walls").replaceChildren();
  Object.keys(NEXT_WALL).forEach((wall) => elevation(wall, room, placements));
}
