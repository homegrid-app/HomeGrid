// Shared prototype kit: real data, plan drawing, Ledger demo, reveal, render loop, variant switcher.
// Each variant page styles the hg-* classes in its own world.
"use strict";
(() => {
  const ROOMS = window.HG_ROOMS;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const eur = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" });
  const eur0 = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
  const CAT = {
    bed: "Bed", wardrobe: "Wardrobe", dresser: "Chest of drawers", nightstand: "Bedside table", desk: "Desk", chair: "Chair",
    table_lamp: "Table lamp", floor_lamp: "Floor lamp", plant: "Plant", small_plant: "Small plant", sofa: "Sofa", armchair: "Armchair",
    tv_unit: "TV unit", coffee_table: "Coffee table", bookcase: "Bookcase",
  };
  const ROOM_NAME = { bedroom: "Bedroom", living_room: "Living room", study: "Study" };
  const DECOR = new Set(["table_lamp", "floor_lamp", "plant", "small_plant"]);
  const BUDGETS = [400, 600, 800, 1200];

  const FACTS = {
    products: 460, models3d: 407, trainRooms: 8102, testRooms: 907, rooms: 9009, pairs: 31368,
    modelAcc: 86.8, rulesAcc: 53.1, catalogDate: "27 November 2026", roomTypes: 4, categories: 13,
  };
  const FAQ = [
    ["Can I buy the IKEA products it picks?", "Yes. Every piece links to its page on IKEA Italia, with the price from the catalog copy of 27 November 2026."],
    ["Which room types can it plan?", "Bedrooms, living rooms, kitchens and studies, from 1 to 20 metres a side."],
    ["Does it plan L-shaped rooms?", "Not yet. HomeGrid plans rectangular rooms only."],
    ["Can I choose a product myself?", "Yes. Pick a product for any slot and HomeGrid places the rest around it."],
    ["Is the budget a hard limit?", "Yes. The total never goes over the budget you set, and you can also cap the price of a single piece."],
    ["Do I need an account to use HomeGrid?", "No. HomeGrid runs on your own computer, and your rooms stay there."],
  ];
  const STEPS = [
    ["Describe the room", "Width and depth in centimetres, the room type, and where the doors and windows are."],
    ["Set the budget", "A total for the room and, if you want, a limit for any one piece."],
    ["Get a furnished plan", "Real IKEA pieces placed inside the walls, clear of doors and windows, with a wall colour that suits them."],
  ];

  const plan = (type, budget) => ROOMS[type].plans[budget];

  // SVG floor plan. theme: wall, floor, stroke, text, door, window, dims, font, real (use product colours), label
  function planSVG(type, budget, t = {}) {
    const room = ROOMS[type];
    const p = plan(type, budget);
    const W = room.width, D = room.depth, pad = t.dims ? 44 : 10;
    const th = { wall: "#111", floor: "none", stroke: "rgb(0 0 0 / .35)", text: "#111", door: "#111", window: "#111", font: "inherit", real: true, label: true, sw: 1.2, ...t };
    const ink = (hex) => {
      const n = parseInt(hex.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
      return (r * 299 + g * 587 + b * 114) / 1000 > 150 ? "#111" : "#fff";
    };
    let pieces = "";
    let i = 0;
    for (const [name, cat, , colour, x, y, w, d, onTop] of p.pieces) {
      const k = i++;
      if (DECOR.has(cat)) {
        const r = Math.min(w, d) / 2 + 2;
        const fill = cat.includes("lamp") ? (th.lamp || "#E8B64C") : (th.plant || "#4E8F5A");
        pieces += `<g class="pc pc--decor" style="--i:${k}"><circle cx="${x + w / 2}" cy="${y + d / 2}" r="${Math.min(14, Math.max(r * 0.6, 6))}" fill="${fill}"/></g>`;
        continue;
      }
      const fill = th.real ? colour : th.fill;
      const big = Math.min(w, d) >= 40 && w * d > 2600;
      const fs = Math.min(13, w / (name.length * 0.62 + 1));
      const label = th.label && big && fs > 6.5
        ? `<text x="${x + w / 2}" y="${y + d / 2}" font-size="${fs.toFixed(1)}" fill="${th.real ? ink(colour) : th.text}" text-anchor="middle" dominant-baseline="central">${name.split(" / ")[0]}</text>` : "";
      pieces += `<g class="pc" style="--i:${k}"><title>${name} · ${CAT[cat] || cat}</title><rect x="${x}" y="${y}" width="${w}" height="${d}" rx="${th.rx ?? 2}" fill="${fill}" stroke="${th.stroke}" stroke-width="${th.sw}"/>${label}</g>`;
    }
    const seg = (o, len) => {
      const a = o.offset, b = o.offset + o.width;
      return { north: [a, 0, b, 0], south: [a, D, b, D], west: [0, a, 0, b], east: [W, a, W, b] }[o.wall];
    };
    let openings = "";
    for (const o of room.openings) {
      const [x1, y1, x2, y2] = seg(o);
      if (o.type === "window") openings += `<path class="hg-win" d="M${x1} ${y1}L${x2} ${y2}" stroke="${th.window}" stroke-width="5"/>`;
      else {
        const gap = th.floor === "none" ? (th.bg || "#fff") : th.floor;
        const r = o.width;
        // door leaf swings into the room
        const arc = {
          south: `M${x1} ${D}V${D - r}A${r} ${r} 0 0 1 ${x2} ${D}`,
          north: `M${x1} 0V${r}A${r} ${r} 0 0 0 ${x2} 0`,
          west: `M0 ${y1}H${r}A${r} ${r} 0 0 1 0 ${y2}`,
          east: `M${W} ${y1}H${W - r}A${r} ${r} 0 0 0 ${W} ${y2}`,
        }[o.wall];
        openings += `<path d="M${x1} ${y1}L${x2} ${y2}" stroke="${gap}" stroke-width="8"/><path class="hg-door" d="${arc}" fill="none" stroke="${th.door}" stroke-width="1" stroke-dasharray="3 3"/>`;
      }
    }
    const dims = th.dims ? `<g class="hg-dims" stroke="${th.dims}" fill="${th.dims}" font-size="11"><path d="M0 -24H${W}M0 -30V-18M${W} -30V-18M-24 0V${D}M-30 0H-18M-30 ${D}H-18" fill="none"/><text stroke="none" x="${W / 2}" y="-32" text-anchor="middle">${W} cm</text><text stroke="none" x="-32" y="${D / 2}" text-anchor="middle" transform="rotate(-90 -32 ${D / 2})">${D} cm</text></g>` : "";
    return `<svg class="hg-svg" viewBox="${-pad} ${-pad} ${W + pad * 2} ${D + pad * 2}" font-family="${th.font}" role="img" aria-label="${ROOM_NAME[type]} plan, ${W} by ${D} cm, ${p.pieces.length} IKEA pieces, ${eur.format(p.total)}">${dims}<rect class="hg-floor" width="${W}" height="${D}" fill="${th.floor}"/>${pieces}<rect width="${W}" height="${D}" fill="none" stroke="${th.wall}" stroke-width="6"/>${openings}</svg>`;
  }

  // Replays the entrance of an element's pieces: drop class, force style, add class.
  function replay(el, cls = "is-in") {
    el.classList.remove(cls);
    void el.offsetWidth;
    el.classList.add(cls);
  }

  function countUp(el, to, { dur = 900, fmt = (v) => eur.format(v), from = 0 } = {}) {
    if (reduce) { el.textContent = fmt(to); return; }
    const t0 = performance.now();
    const step = (now) => {
      const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 4);
      el.textContent = fmt(from + (to - from) * e);
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // Ledger demo: real plans for 3 rooms x 4 budgets.
  function ledger(root, theme = {}, opts = {}) {
    let type = opts.type || "bedroom", budget = opts.budget || 800, shown = 0;
    root.classList.add("hg-ledger");
    root.innerHTML = `
      <div class="hg-controls">
        <div class="hg-seg" role="radiogroup" aria-label="Room">${Object.keys(ROOMS).map((k) => `<button type="button" role="radio" data-room="${k}">${ROOM_NAME[k]}</button>`).join("")}</div>
        <div class="hg-seg" role="radiogroup" aria-label="Budget">${BUDGETS.map((b) => `<button type="button" role="radio" data-budget="${b}">${eur0.format(b)}</button>`).join("")}</div>
      </div>
      <div class="hg-body">
        <div class="hg-plan"></div>
        <div class="hg-list">
          <ol class="hg-rows"></ol>
          <div class="hg-sum"><span class="hg-total">€0.00</span><span class="hg-of"></span></div>
          <div class="hg-meter" aria-hidden="true"><i></i></div>
          <p class="hg-meta"></p>
        </div>
      </div>`;
    const $ = (s) => root.querySelector(s);
    function render() {
      const p = plan(type, budget);
      root.querySelectorAll("[data-room]").forEach((b) => b.setAttribute("aria-checked", b.dataset.room === type));
      root.querySelectorAll("[data-budget]").forEach((b) => b.setAttribute("aria-checked", +b.dataset.budget === budget));
      $(".hg-plan").innerHTML = planSVG(type, budget, theme);
      $(".hg-rows").innerHTML = p.pieces.map(([n, c, pr, col], i) =>
        `<li class="hg-row" style="--i:${i}"><span class="hg-sw" style="background:${col}"></span><span class="hg-name">${n}</span><span class="hg-cat">${CAT[c] || c}</span><span class="hg-price">${eur.format(pr)}</span></li>`).join("");
      $(".hg-of").textContent = `of ${eur0.format(budget)}`;
      $(".hg-meta").textContent = `${ROOM_NAME[type]}, ${ROOMS[type].width} × ${ROOMS[type].depth} cm · ${p.pieces.length} pieces · planned in ${p.ms} ms`;
      countUp($(".hg-total"), p.total, { from: shown });
      shown = p.total;
      $(".hg-meter i").style.transform = `scaleX(${(p.total / budget).toFixed(4)})`;
      replay(root);
      opts.onChange?.(type, budget, p);
    }
    root.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.room) type = b.dataset.room;
      if (b.dataset.budget) budget = +b.dataset.budget;
      render();
    });
    let started = false;
    const io = new IntersectionObserver(([en]) => { if (en.isIntersecting && !started) { started = true; render(); io.disconnect(); } }, { threshold: 0.25 });
    io.observe(root);
    // draw once now so the box has its height (no layout shift); the entrance plays on view
    const p = plan(type, budget);
    $(".hg-plan").innerHTML = planSVG(type, budget, theme);
    $(".hg-rows").innerHTML = p.pieces.map(() => `<li class="hg-row"><span class="hg-sw"></span><span class="hg-name">&nbsp;</span><span class="hg-cat"></span><span class="hg-price"></span></li>`).join("");
    return { render, set: (t, b) => { type = t; budget = b; render(); } };
  }

  // Hero preview: cycles through real plans; hover or focus pauses it.
  function cycle(el, theme = {}, { every = 4200, onChange, order } = {}) {
    const seq = order || [["bedroom", 800], ["living_room", 1200], ["study", 600], ["bedroom", 400], ["living_room", 600]];
    let i = 0, paused = false, timer;
    const show = () => {
      const [t, b] = seq[i % seq.length];
      el.innerHTML = planSVG(t, b, theme);
      replay(el);
      onChange?.(t, b, plan(t, b));
    };
    const tick = () => { if (!paused && !document.hidden) { i++; show(); } timer = setTimeout(tick, every); };
    el.addEventListener("pointerenter", () => (paused = true));
    el.addEventListener("pointerleave", () => (paused = false));
    show();
    if (!reduce) timer = setTimeout(tick, every);
    return { next: () => { i++; show(); }, go: (k) => { i = k; show(); } };
  }

  function faq(el) {
    el.innerHTML = FAQ.map(([q, a]) => `<details class="hg-q"><summary><span>${q}</span><i aria-hidden="true"></i></summary><p>${a}</p></details>`).join("");
  }

  // Elements with [data-r] get .is-in once they enter the viewport. --d sets a delay.
  function reveal(sel = "[data-r]") {
    const els = document.querySelectorAll(sel);
    if (reduce || !("IntersectionObserver" in window)) { els.forEach((e) => e.classList.add("is-in")); return; }
    const io = new IntersectionObserver((list) => list.forEach((en) => {
      if (en.isIntersecting) { en.target.classList.add("is-in"); io.unobserve(en.target); }
    }), { threshold: 0.15, rootMargin: "0px 0px -6% 0px" });
    els.forEach((e) => io.observe(e));
  }

  // Shared pointer and scroll state, smoothed.
  const input = { x: 0.5, y: 0.5, sx: 0.5, sy: 0.5, scroll: 0, progress: 0, vh: innerHeight };
  addEventListener("pointermove", (e) => { input.x = e.clientX / innerWidth; input.y = e.clientY / innerHeight; }, { passive: true });
  const onScroll = () => {
    input.scroll = scrollY;
    input.progress = scrollY / Math.max(1, document.documentElement.scrollHeight - innerHeight);
  };
  addEventListener("scroll", onScroll, { passive: true });
  addEventListener("resize", () => { input.vh = innerHeight; onScroll(); });

  // rAF loop paused when the tab is hidden. With reduced motion it draws one frame only.
  function loop(fn) {
    let last = performance.now(), id = 0, t = 0;
    const frame = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now; t += dt;
      input.sx += (input.x - input.sx) * Math.min(1, dt * 4);
      input.sy += (input.y - input.sy) * Math.min(1, dt * 4);
      fn(t, dt, input);
      id = requestAnimationFrame(frame);
    };
    if (reduce) { onScroll(); fn(0, 0, input); return; }
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) cancelAnimationFrame(id);
      else { last = performance.now(); id = requestAnimationFrame(frame); }
    });
    id = requestAnimationFrame(frame);
  }

  // Canvas sized to its box at device pixel ratio (capped at 2).
  function canvas(el) {
    const ctx = el.getContext("2d");
    const c = { el, ctx, w: 0, h: 0, dpr: 1 };
    const fit = () => {
      const r = el.getBoundingClientRect();
      c.dpr = Math.min(2, devicePixelRatio || 1);
      c.w = r.width; c.h = r.height;
      el.width = Math.round(r.width * c.dpr); el.height = Math.round(r.height * c.dpr);
      ctx.setTransform(c.dpr, 0, 0, c.dpr, 0, 0);
      c.onResize?.();
    };
    new ResizeObserver(fit).observe(el);
    fit();
    return c;
  }

  // Floating variant bar: keys 1-9 open v1-v9, 0 opens v10, H opens the hub.
  const NAMES = ["Spatial Grid", "Gallery", "Neural Field", "Swiss Ledger", "Paper & Light", "Monolith", "Light Stream", "Orbit", "Signal", "Studio"];
  function switcher(current) {
    const bar = document.createElement("nav");
    bar.className = "hg-switch";
    bar.setAttribute("aria-label", "Prototype versions");
    bar.innerHTML = `<a href="index.html" class="hg-switch__hub" title="All versions (H)">All</a>` +
      NAMES.map((n, i) => `<a href="v${i + 1}.html" title="${n} (${(i + 1) % 10})"${i + 1 === current ? ' aria-current="page"' : ""}>${(i + 1) % 10}</a>`).join("");
    document.body.append(bar);
    addEventListener("keydown", (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
      if (/^[0-9]$/.test(e.key)) location.href = `v${e.key === "0" ? 10 : e.key}.html`;
      else if (e.key === "h" || e.key === "H") location.href = "index.html";
    });
  }

  window.HG = { ROOMS, FACTS, FAQ, STEPS, CAT, ROOM_NAME, BUDGETS, NAMES, eur, eur0, reduce, plan, planSVG, ledger, cycle, faq, reveal, loop, canvas, input, countUp, replay, switcher };
})();
