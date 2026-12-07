// Visualizzatore 3D: la stanza con i modelli veri IKEA dove esistono,
// altrimenti un parallelepipedo con misure e colore del prodotto.
// Nella scena le unità sono metri: x = x della pianta, z = y della pianta.
import * as THREE from "three";
import { OrbitControls } from "./vendor/three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "./vendor/three/examples/jsm/loaders/GLTFLoader.js";
import { DRACOLoader } from "./vendor/three/examples/jsm/loaders/DRACOLoader.js";

const WALL_HEIGHT = 2.7;
const OVERSIZE = 0.15; // oltre questo (m) un modello invaderebbe i mobili vicini
const MATTRESS = { thickness: 0.16, margin: 0.05, colour: "#e8e1d3" };
const TRIM = "#fbfaff"; // cornici e battiscopa
const PLANK = 1.6; // lato (m) del quadrato di parquet che si ripete
// modelli disegnati con il davanti verso -z: vanno girati di 180°
const FACES_BACK = ["ikea-70494588"]; // EKERÖ - Poltrona (Bomstad nero)
const LAMPS = ["floor_lamp", "table_lamp"];
const PLANTS = ["plant", "small_plant"];
// luce di giorno e serale: cielo, pavimento riflesso, intensità e sole
const MOODS = {
  day: { sky: "#ffffff", bounce: "#b9a9c9", ambient: 1.45, sun: 1.15, around: "#b4afc4", glow: "#ffffff" },
  evening: { sky: "#8f8ac4", bounce: "#3b2f3f", ambient: 0.55, sun: 0.12, around: "#322d45", glow: "#8d7f9c" },
};

const theme = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const box = document.getElementById("viewer");
const status = document.getElementById("viewer-status");

const cache = new Map(); // indirizzo -> promessa del modello già caricato
let renderer, scene, camera, controls, content, shownRoom = "", size = { width: 4, depth: 3.5 };
let sky, sun, environments, evening = false;
let fromTop = false, moved = false; // visuale scelta, e se è stata cambiata a mano
// ingresso dei mobili (solo con <body data-entrance="drop">): ogni mobile scende al suo passo del conto
let lifts = [], drops = new Map(), dropFrame = 0, dropSafety = 0;

function setup() {
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  box.append(renderer.domElement);
  scene = new THREE.Scene();
  environments = Object.fromEntries(Object.entries(MOODS)
    .map(([name, mood]) => [name, surroundings(renderer, mood)]));
  sky = new THREE.HemisphereLight();
  sun = new THREE.DirectionalLight("#fff6ea");
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.02;
  sun.shadow.radius = 4;
  scene.add(sky, sun, sun.target);
  camera = new THREE.PerspectiveCamera(45, 1, 0.2, 80);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.maxPolarAngle = Math.PI / 2 - 0.02; // non si va sotto il pavimento
  controls.addEventListener("change", render);
  controls.addEventListener("start", () => (moved = true));
  new ResizeObserver(resize).observe(box);
  resize();
}

// un ambiente da riflettere: senza, specchi e metalli risultano neri
function surroundings(target, mood) {
  const around = new THREE.Scene();
  around.background = new THREE.Color(mood.around);
  const glow = new THREE.Mesh(
    new THREE.PlaneGeometry(12, 12),
    new THREE.MeshBasicMaterial({ color: mood.glow, side: THREE.DoubleSide }),
  );
  glow.rotation.x = Math.PI / 2;
  glow.position.y = 4;
  around.add(glow);
  const generator = new THREE.PMREMGenerator(target);
  const texture = generator.fromScene(around, 0.04).texture;
  generator.dispose();
  glow.geometry.dispose();
  glow.material.dispose();
  return texture;
}

function light() {
  const mood = MOODS[evening ? "evening" : "day"];
  scene.environment = environments[evening ? "evening" : "day"];
  sky.color.set(mood.sky);
  sky.groundColor.set(mood.bounce);
  sky.intensity = mood.ambient;
  sun.intensity = mood.sun;
  box.classList.toggle("evening", evening);
  content?.traverse((node) => {
    if (node.isPointLight) node.visible = evening;
    if (node.userData.shade) node.material.emissiveIntensity = evening ? 0.9 : 0.15;
  });
}

function frame(top) {
  fromTop = top;
  moved = false;
  const { width, depth } = size;
  if (top) {
    const need = Math.max(depth, width / camera.aspect) * 1.12;
    // il margine in altezza tiene conto dei mobili alti, più vicini alla camera
    const high = need / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))) + 1.9;
    camera.position.set(width / 2, high, depth / 2 + 0.01);
    controls.target.set(width / 2, 0, depth / 2);
  } else {
    // negli schermi stretti la camera si allontana, così i lati non vengono tagliati
    const reach = Math.max(width, depth) * Math.max(1, 1.3 / camera.aspect);
    camera.position.set(width / 2, reach * 0.98, depth + reach * 0.7);
    controls.target.set(width / 2, 0.35, depth / 2);
  }
  controls.update();
  render();
}

function resize() {
  const { clientWidth: width, clientHeight: height } = box;
  if (!width || !height) return;
  renderer.setSize(width, height);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  // finché la visuale non è stata toccata si adatta alle nuove proporzioni
  if (content && !moved) frame(fromTop);
  else render();
}

function render() {
  renderer.render(scene, camera);
}

// superficie piatta visibile solo dal davanti: i muri tra la camera e la stanza spariscono
function panel(width, height, colour, parent) {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(width, height),
    new THREE.MeshLambertMaterial({ color: colour }),
  );
  parent.add(mesh);
  return mesh;
}

// parquet disegnato al momento, nel colore del tema
function parquet(width, depth) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 512;
  const pen = canvas.getContext("2d");
  pen.fillStyle = theme("--floor");
  pen.fillRect(0, 0, 512, 512);
  const row = 64;
  for (let i = 0; i < 8; i += 1) {
    const start = (i * 197) % 512; // giunti sfalsati
    [0, 256].forEach((step, half) => {
      const x = (start + step) % 512;
      pen.fillStyle = `rgba(${(i + half) % 3 ? "255,255,255" : "90,60,30"},${0.03 + ((i * 7 + half * 3) % 5) * 0.012})`;
      pen.fillRect(x, i * row, 256, row);
      pen.fillRect(x - 512, i * row, 256, row);
      pen.fillStyle = theme("--floor-line");
      pen.fillRect(x, i * row, 2, row);
    });
    pen.fillStyle = theme("--floor-line");
    pen.fillRect(0, i * row, 512, 2);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(width / PLANK, depth / PLANK);
  texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return texture;
}

function buildRoom(room, parent) {
  const width = room.width / 100;
  const depth = room.depth / 100;
  const floor = panel(width, depth, "#ffffff", parent);
  floor.material.map = parquet(width, depth);
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(width / 2, 0, depth / 2);
  floor.receiveShadow = true;
  const slab = new THREE.Mesh(
    new THREE.BoxGeometry(width + 0.12, 0.1, depth + 0.12),
    new THREE.MeshLambertMaterial({ color: theme("--ground") }),
  );
  slab.position.set(width / 2, -0.052, depth / 2);
  parent.add(slab);
  // per ogni muro: dove sta il punto a distanza `along` dall'angolo, e verso dove guarda
  const walls = {
    north: { length: width, turn: 0, at: (along, off) => [along, off] },
    south: { length: width, turn: Math.PI, at: (along, off) => [along, depth - off] },
    west: { length: depth, turn: Math.PI / 2, at: (along, off) => [off, along] },
    east: { length: depth, turn: -Math.PI / 2, at: (along, off) => [width - off, along] },
  };
  // rettangolo sul muro: centro a `along` e altezza `y`, staccato di `off`
  const on = (wall, along, y, w, h, colour, off) => {
    const mesh = panel(w, h, colour, parent);
    const [x, z] = wall.at(along, off);
    mesh.position.set(x, y, z);
    mesh.rotation.y = wall.turn;
    mesh.receiveShadow = true;
    return mesh;
  };
  Object.values(walls).forEach((wall) => {
    on(wall, wall.length / 2, WALL_HEIGHT / 2, wall.length, WALL_HEIGHT, room.wall_color, 0);
    on(wall, wall.length / 2, 0.04, wall.length, 0.08, TRIM, 0.002);
  });
  room.openings.forEach((o) => {
    const wall = walls[o.wall];
    const height = Math.min(o.height / 100, WALL_HEIGHT - o.sill / 100);
    if (height <= 0) return;
    const [along, w, low] = [(o.offset + o.width / 2) / 100, o.width / 100, o.sill / 100];
    const middle = low + height / 2;
    const door = o.kind === "door";
    on(wall, along, middle + (door ? 0.03 : 0), w + 0.1, height + (door ? 0.06 : 0.1), TRIM, 0.004);
    const inside = on(wall, along, middle, w, height, theme(door ? "--door" : "--window"), 0.007);
    if (door) {
      on(wall, along + w * 0.34, low + Math.min(1, height / 2), 0.1, 0.035, TRIM, 0.01);
    } else {
      inside.material.emissive.set(theme("--window"));
      inside.material.emissiveIntensity = 0.25;
      on(wall, along, middle, 0.035, height, TRIM, 0.01);
      on(wall, along, middle, w, 0.035, TRIM, 0.01);
    }
  });
}

function mesh(geometry, colour, y, parent) {
  const part = new THREE.Mesh(geometry, new THREE.MeshLambertMaterial({ color: colour }));
  part.position.y = y;
  part.castShadow = true;
  parent.add(part);
  return part;
}

// lampada disegnata: base, stelo e paralume
function lamp(item) {
  const group = new THREE.Group();
  const [w, h] = [Math.min(item.width, item.depth) / 100, item.height / 100];
  const shade = Math.min(h * 0.3, w * 0.9);
  mesh(new THREE.CylinderGeometry(w * 0.3, w * 0.34, 0.03, 24), "#8b86a0", 0.015, group);
  mesh(new THREE.CylinderGeometry(0.012, 0.012, h - shade, 10), "#8b86a0", (h - shade) / 2, group);
  const top = mesh(
    new THREE.CylinderGeometry(w * 0.34, w * 0.5, shade, 28, 1, true),
    item.color, h - shade / 2, group,
  );
  top.material.side = THREE.DoubleSide;
  top.material.emissive.set("#ffd89a");
  top.userData.shade = true;
  top.castShadow = false;
  return group;
}

// pianta disegnata: vaso e ciuffi di foglie
function plant(item) {
  const group = new THREE.Group();
  const [w, h] = [Math.min(item.width, item.depth) / 100, item.height / 100];
  const pot = Math.min(h * 0.32, w);
  mesh(new THREE.CylinderGeometry(w * 0.36, w * 0.27, pot, 24), "#e7b49a", pot / 2, group);
  const leaves = h - pot;
  const count = 14;
  for (let i = 0; i < count; i += 1) {
    const level = i / (count - 1); // 0 in basso, 1 in cima
    const radius = Math.min(w * 0.24, leaves * 0.28);
    const spread = (w / 2 - radius) * Math.sin(Math.PI * (0.2 + level * 0.7));
    const leaf = mesh(
      new THREE.IcosahedronGeometry(radius, 0), ["#5fae7b", "#74c291", "#4f9a6c"][i % 3],
      pot + radius * 0.7 + level * Math.max(leaves - radius * 1.7, 0), group,
    );
    leaf.position.x = Math.cos(i * 2.4) * spread;
    leaf.position.z = Math.sin(i * 2.4) * spread;
    leaf.rotation.set(i, i * 2, i * 3);
  }
  return group;
}

// base cucina disegnata: zoccolo, ante con maniglia e piano di lavoro
function cabinet(item) {
  const group = new THREE.Group();
  const [w, h, d] = [item.width, item.height, item.depth].map((v) => v / 100);
  const [plinth, worktop] = [0.08, 0.04];
  const body = h - plinth - worktop;
  mesh(new THREE.BoxGeometry(w, plinth, d - 0.06), "#6d6880", plinth / 2, group).position.z = -0.03;
  mesh(new THREE.BoxGeometry(w, body, d - 0.02), item.color, plinth + body / 2, group).position.z = -0.01;
  mesh(new THREE.BoxGeometry(w, worktop, d), "#b99a7c", h - worktop / 2, group);
  const doors = w > 0.5 ? 2 : 1;
  for (let i = 0; i < doors; i += 1) {
    const centre = -w / 2 + (w / doors) * (i + 0.5);
    const door = mesh(
      new THREE.BoxGeometry(w / doors - 0.012, body - 0.012, 0.012),
      item.color, plinth + body / 2, group,
    );
    door.position.set(centre, door.position.y, d / 2 - 0.014);
    const handle = mesh(new THREE.BoxGeometry(Math.min(0.12, w / doors / 2), 0.012, 0.012), "#6d6880", h - worktop - 0.07, group);
    handle.position.set(centre, handle.position.y, d / 2 - 0.004);
  }
  return group;
}

function placeholder(item) {
  if (item.category === "kitchen_unit") return cabinet(item);
  if (LAMPS.includes(item.category)) return lamp(item);
  if (PLANTS.includes(item.category)) return plant(item);
  const group = new THREE.Group();
  const body = mesh(
    new THREE.BoxGeometry(item.width / 100, item.height / 100, item.depth / 100),
    item.color, item.height / 200, group,
  );
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(body.geometry),
    new THREE.LineBasicMaterial({ color: "#5a5272" }),
  );
  body.add(edges);
  return group;
}

let loader;

function load(url) {
  if (!loader) {
    const draco = new DRACOLoader().setDecoderPath(new URL("./vendor/three/examples/jsm/libs/draco/gltf/", import.meta.url).href);
    loader = new GLTFLoader().setDRACOLoader(draco);
  }
  if (!cache.has(url)) {
    const promise = loader.loadAsync(url).then((gltf) => solid(gltf.scene));
    promise.catch(() => cache.delete(url)); // la prossima volta si riprova
    cache.set(url, promise);
  }
  return cache.get(url);
}

// Alcuni modelli dichiarano trasparenti parti che coprono le ante: three.js
// allora non ne registra la profondità e da certe visuali si vede attraverso.
function solid(root) {
  root.traverse((node) => {
    if (node.isMesh) node.castShadow = node.receiveShadow = true;
    [node.material].flat().forEach((material) => {
      if (!material?.transparent) return;
      material.depthWrite = true;
      material.alphaTest = 0.05; // i punti del tutto trasparenti restano buchi
      // sono strati quasi complanari al corpo del mobile: si portano appena
      // davanti, altrimenti "sfarfallano"
      material.polygonOffset = true;
      material.polygonOffsetFactor = -1;
      material.polygonOffsetUnits = -4;
    });
  });
  return root;
}

// IKEA vende le strutture letto senza materasso: se ne disegna uno indicativo,
// appoggiato sulle doghe (l'altezza che si incontra scendendo vicino al centro)
// le misure sono quelle del modello caricato, non del catalogo: alcuni letti
// (con contenitori) hanno il catalogo più largo del modello
function mattress(model, item) {
  const [modelWidth, , modelDepth] = model.userData.size;
  const width = Math.min(item.width, modelWidth) / 100;
  const depth = Math.min(item.depth, modelDepth) / 100;
  model.updateMatrixWorld(true);
  const ray = new THREE.Raycaster();
  const down = new THREE.Vector3(0, -1, 0);
  const hits = [];
  for (const x of [-0.2, -0.1, 0, 0.1, 0.2]) {
    for (const z of [-0.25, -0.15, -0.05, 0.05, 0.15, 0.25]) {
      ray.set(new THREE.Vector3(x * width, 5, z * depth), down);
      const first = ray.intersectObject(model, true)[0];
      if (first) hits.push(first.point.y);
    }
  }
  hits.sort((a, b) => a - b);
  // il valore alto ma non il massimo: ignora i vuoti tra le doghe e le sporgenze
  const base = hits.length ? hits[Math.floor(hits.length * 0.75)] : 0.3;
  const bed = new THREE.Mesh(
    new THREE.BoxGeometry(
      width - MATTRESS.margin * 2, MATTRESS.thickness, depth - MATTRESS.margin * 2,
    ),
    new THREE.MeshLambertMaterial({ color: MATTRESS.colour }),
  );
  bed.position.y = base + MATTRESS.thickness / 2;
  bed.userData.own = true;
  bed.castShadow = bed.receiveShadow = true;
  window.viewerInfo?.mattresses.push({ name: item.name, base: Math.round(base * 100) });
  return bed;
}

// porta il modello in metri, con la larghezza lungo x, centrato e appoggiato a terra
function fit(source, item) {
  const model = source.clone(true);
  const holder = new THREE.Group();
  holder.add(model);
  let size = new THREE.Box3().setFromObject(holder).getSize(new THREE.Vector3());
  if (Math.max(size.x, size.y, size.z) > 20) holder.scale.setScalar(0.001); // era in millimetri
  size = new THREE.Box3().setFromObject(holder).getSize(new THREE.Vector3());
  const width = item.width / 100;
  const depth = item.depth / 100;
  const straight = Math.abs(size.x - width) + Math.abs(size.z - depth);
  const turned = Math.abs(size.z - width) + Math.abs(size.x - depth);
  if (turned + 0.1 < straight) holder.rotation.y = Math.PI / 2;
  if (FACES_BACK.includes(item.id)) holder.rotation.y += Math.PI;
  const bounds = new THREE.Box3().setFromObject(holder);
  const centre = bounds.getCenter(new THREE.Vector3());
  holder.position.set(-centre.x, -bounds.min.y, -centre.z);
  holder.userData.size = bounds.getSize(new THREE.Vector3()).toArray().map((v) => Math.round(v * 100));
  return holder;
}

function release(group) {
  // si liberano solo le forme create qui: quelle dei modelli restano in cache
  group.traverse((node) => {
    if (node.isPointLight) node.dispose();
    if (!node.userData.own) return;
    node.geometry.dispose();
    node.material.map?.dispose();
    node.material.dispose();
  });
}

function markOwn(root) {
  root.traverse((node) => {
    if (node.geometry) node.userData.own = true;
  });
}

// altezza del piano su cui appoggiare: si scende con dei raggi sul mobile caricato;
// se non si trova niente di plausibile vale l'altezza del catalogo
function surface(p, support, spot) {
  content.updateMatrixWorld(true);
  const ray = new THREE.Raycaster();
  const down = new THREE.Vector3(0, -1, 0);
  const hits = [];
  for (const x of [-0.25, 0, 0.25]) {
    for (const z of [-0.25, 0, 0.25]) {
      ray.set(new THREE.Vector3(
        spot.position.x + (x * p.footprint_width) / 100, p.elevation / 100 + 0.25,
        spot.position.z + (z * p.footprint_depth) / 100,
      ), down);
      const first = ray.intersectObject(support, true).find((hit) => hit.object.isMesh);
      if (first && first.point.y > p.elevation / 100 - 0.35) hits.push(first.point.y);
    }
  }
  return hits.length ? Math.max(...hits) : p.elevation / 100;
}

// annulla le discese in corso e appoggia subito ogni mobile
function settleDrops() {
  clearTimeout(dropSafety);
  cancelAnimationFrame(dropFrame);
  dropFrame = 0;
  drops.clear();
  lifts.forEach((lift) => { lift.position.y = 0; lift.visible = true; });
}

function dropTick(now) {
  for (const [lift, d] of drops) {
    const t = Math.min(1, (now - d.start) / d.duration);
    const e = 1 - Math.pow(1 - t, 4); // ease-out quart, senza rimbalzo
    lift.position.y = d.from * (1 - e);
    if (t >= 1) drops.delete(lift);
  }
  render();
  dropFrame = drops.size ? requestAnimationFrame(dropTick) : 0;
}

window.addEventListener("ledger-step", (event) => {
  const lift = lifts[event.detail && event.detail.index];
  if (!lift || lift.visible) return;
  const fast = document.body.classList.contains("ledger-fast");
  lift.visible = true;
  lift.position.y = fast ? 0.25 : 0.6;
  drops.set(lift, { from: lift.position.y, duration: fast ? 260 : 520, start: performance.now() });
  if (!dropFrame) dropFrame = requestAnimationFrame(dropTick);
});

function show(data) {
  if (!renderer) setup();
  settleDrops();
  if (content) {
    scene.remove(content);
    release(content);
  }
  content = new THREE.Group();
  const current = content;
  scene.add(current);
  buildRoom(data.room, current);
  markOwn(current);

  const width = data.room.width / 100;
  const depth = data.room.depth / 100;
  size = { width, depth };
  const reach = Math.max(width, depth);
  sun.position.set(width / 2 + reach * 0.35, reach * 1.6, depth / 2 + reach * 0.55);
  sun.target.position.set(width / 2, 0, depth / 2);
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 0.5, far: reach * 4 });
  sun.shadow.camera.updateProjectionMatrix();
  const shape = `${width}x${depth}`;
  if (shape !== shownRoom) { // rimescolando, la visuale scelta resta
    shownRoom = shape;
    frame(false);
  }

  const total = data.placements.length;
  const real = data.placements.filter((p) => p.model).length;
  const report = { real, failed: 0, sizes: [], mattresses: [], heights: [], done: false };
  window.viewerInfo = report;
  const describe = (pending) => {
    const shown = real - report.failed;
    status.textContent = `Real IKEA models: ${shown} of ${total} products` +
      (pending ? " (loading…)." : shown < total
        ? ". The rest are drawn as boxes at their catalog size." : ".") +
      (data.placements.some((p) => p.item.category === "bed" && p.model)
        ? " The mattress is a stand-in: IKEA sells it separately." : "") +
      " Drag to orbit, scroll to zoom.";
  };

  const entering = document.body.dataset.entrance === "drop" &&
    !matchMedia("(prefers-reduced-motion: reduce)").matches;
  lifts = [];
  const spots = data.placements.map((p) => {
    // il lift è solo uno spostamento verticale del genitore: resting continua a muovere spot
    const lift = new THREE.Group();
    if (entering) {
      lift.position.y = 0.6;
      lift.visible = false;
    }
    current.add(lift);
    lifts.push(lift);
    const spot = new THREE.Group();
    spot.position.set(
      (p.x + p.footprint_width / 2) / 100, p.elevation / 100, (p.y + p.footprint_depth / 2) / 100,
    );
    spot.rotation.y = -THREE.MathUtils.degToRad(p.rotation); // a 0 il davanti guarda +z
    lift.add(spot);
    const stand = placeholder(p.item);
    markOwn(stand);
    spot.add(stand);
    if (LAMPS.includes(p.item.category)) {
      const glow = new THREE.PointLight("#ffc98a", p.item.category === "floor_lamp" ? 3.2 : 1.4, 6, 2);
      glow.position.y = (p.item.height / 100) * 0.85;
      glow.visible = evening;
      spot.add(glow);
    }
    return { spot, stand };
  });
  // sicurezza: se il conto non arriva (nessuna scheda, conto interrotto) i mobili compaiono comunque
  if (entering) dropSafety = setTimeout(() => {
    if (current !== content) return;
    lifts.forEach((lift) => { if (!lift.visible) { lift.position.y = 0; lift.visible = true; } });
    render();
  }, 5000);

  const loading = data.placements.map((p, index) => {
    if (!p.model) return Promise.resolve();
    const { spot, stand } = spots[index];
    return load(p.model).then((source) => {
      if (current !== content) return; // nel frattempo è arrivata un'altra stanza
      const model = fit(source, p.item);
      const [across, , deep] = model.userData.size;
      if (across > p.item.width + OVERSIZE * 100 || deep > p.item.depth + OVERSIZE * 100) {
        // il modello non corrisponde alle misure del catalogo: resta il disegno
        report.failed += 1;
        return;
      }
      report.sizes.push({ name: p.item.name, catalog: [p.item.width, p.item.height, p.item.depth], model: model.userData.size });
      spot.remove(stand);
      release(stand);
      // il materasso si misura prima di inserire il modello nella stanza: i raggi
      // usano le coordinate del mobile, non quelle della sua posizione
      const bedding = p.item.category === "bed" ? mattress(model, p.item) : null;
      spot.add(model);
      if (bedding) spot.add(bedding);
      render();
    }).catch((error) => {
      report.failed += 1;
      console.warn("model not loaded", p.model, error);
    });
  });
  // ciò che è appoggiato scende sul piano vero appena il mobile sotto è pronto
  const resting = data.placements.map((p, index) => {
    if (p.support === null) return null;
    return loading[p.support].then(() => {
      if (current !== content) return;
      const { spot } = spots[index];
      // il piano si misura col mobile sotto già appoggiato, anche se sta ancora scendendo
      const below = lifts[p.support], raised = below.position.y;
      below.position.y = 0;
      spot.position.y = surface(p, spots[p.support].spot, spot);
      below.position.y = raised;
      report.heights.push({ name: p.item.name, catalog: p.elevation, found: Math.round(spot.position.y * 100) });
      render();
    });
  });
  light();
  describe(real > 0);
  render();
  Promise.all([...loading, ...resting]).then(() => {
    if (current !== content) return;
    light();
    describe(false);
    report.done = true;
    render();
  });
}

function update() {
  if (!window.lastLayout) return;
  try {
    show(window.lastLayout);
  } catch (error) {
    status.textContent = "This browser cannot show the 3D view.";
    console.error(error);
  }
}

document.getElementById("evening").addEventListener("click", (event) => {
  evening = !evening;
  event.currentTarget.setAttribute("aria-pressed", String(evening));
  if (!content) return;
  light();
  render();
});
document.getElementById("top-view").addEventListener("click", () => content && frame(true));
document.getElementById("home-view").addEventListener("click", () => content && frame(false));
window.addEventListener("theme", update);
window.addEventListener("layout", update);
update(); // se la prima stanza è arrivata prima di questo modulo
