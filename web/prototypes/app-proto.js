// Shared layer for the planner prototypes (app-v8, app-v10). Runs after ../app.js and only adds:
// a sliding tab indicator, a ledger reveal with a fast mode for repeated re-rolls, and the 1/2 switcher.
"use strict";
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 1. sliding indicator under the active view tab
  const tabs = document.querySelector(".tabs");
  const pill = document.createElement("span");
  pill.className = "tab-pill"; pill.setAttribute("aria-hidden", "true");
  tabs.prepend(pill);
  const place = () => {
    const on = tabs.querySelector('[aria-selected="true"]');
    if (!on) return;
    pill.style.width = `${on.offsetWidth}px`;
    pill.style.transform = `translateX(${on.offsetLeft}px)`;
  };
  new MutationObserver(place).observe(tabs, { attributes: true, subtree: true, attributeFilter: ["aria-selected"] });
  new ResizeObserver(place).observe(tabs);
  document.fonts && document.fonts.ready.then(place);
  place();
  requestAnimationFrame(() => tabs.classList.add("ready"));

  // 2. ledger reveal: full pace on the first plan, snappy when re-rolling within a few seconds
  //    or when "Quick reveal" is on. Replaces app.js's global ledger(), same markup and classes.
  const quick = document.getElementById("quick");
  let timers = [], lastRun = -Infinity;
  const euro = (v) => new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" }).format(v);
  // while app-v8's particle stream is still on screen, the ledger waits for it to land
  window.ledger = function (data) {
    if (window.hgStream && window.hgStream.active) {
      document.body.classList.add("ledger"); // keep pieces and cards hidden under the stream
      const total = document.querySelector("#stats .stat b"), meter = document.querySelector("#stats .meter i");
      if (total) total.textContent = euro(0);
      if (meter) meter.style.transform = "scaleX(0)";
      let done = false;
      const go = () => { if (!done) { done = true; run(data); } };
      addEventListener("stream-landed", go, { once: true });
      setTimeout(go, 4500);
      return;
    }
    run(data);
  };
  function run(data) {
    timers.forEach(clearTimeout); timers = [];
    const $ = (id) => document.getElementById(id);
    const cards = [...$("result").querySelectorAll(".product")];
    const now = performance.now(), fast = (quick && quick.checked) || now - lastRun < 8000;
    lastRun = now;
    document.body.classList.toggle("ledger-fast", fast);
    if (reduce || !cards.length) return;
    const pieces = [...$("room").querySelectorAll(".item")];
    const total = $("stats").querySelector(".stat b");
    const meter = $("stats").querySelector(".meter i");
    const max = data.budget.max_total;
    const step = fast ? Math.min(32, 320 / cards.length) : Math.min(110, 1200 / cards.length);
    const lead = fast ? 40 : 120, hold = fast ? 160 : 380;
    let sum = 0;
    document.body.classList.add("ledger");
    cards.forEach((c) => c.classList.remove("in"));
    pieces.forEach((p) => p.classList.remove("in"));
    total.textContent = euro(0);
    if (meter) meter.style.transform = "scaleX(0)";
    void document.body.offsetWidth;
    data.placements.forEach((p, i) => timers.push(setTimeout(() => {
      sum += p.item.price;
      total.textContent = euro(Math.round(sum * 100) / 100);
      if (meter) meter.style.transform = `scaleX(${Math.min(1, max ? sum / max : 1)})`;
      [cards[i], pieces[i]].forEach((n) => n && n.classList.add("in", "lit"));
      dispatchEvent(new CustomEvent("ledger-step", { detail: { index: i } }));
      timers.push(setTimeout(() => [cards[i], pieces[i]].forEach((n) => n && n.classList.remove("lit")), hold));
    }, lead + i * step)));
    timers.push(setTimeout(() => {
      total.textContent = euro(data.budget.total);
      document.body.classList.remove("ledger");
    }, lead + cards.length * step + hold));
  }

  // 3. switcher between the two planner prototypes: keys 1 and 2
  const PAGES = [["app-v8.html", "Orbit"], ["app-v10.html", "Studio"]];
  const here = PAGES.findIndex(([f]) => location.pathname.endsWith(f));
  if (here < 0) return; // the live planner (web/app.html) has no switcher
  const bar = document.createElement("nav");
  bar.className = "proto-switch"; bar.setAttribute("aria-label", "Planner prototypes");
  bar.innerHTML = PAGES.map(([f, n], i) => `<a href="${f}"${i === here ? ' aria-current="page"' : ""}><kbd>${i + 1}</kbd>${n}</a>`).join("");
  document.body.append(bar);
  addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
    const i = ["1", "2"].indexOf(e.key);
    if (i >= 0 && i !== here) location.href = PAGES[i][0];
  });
})();
