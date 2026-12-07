// Planner preview on the landing page: replays the layout piece by piece and links rows to the plan.
// Visual only (the frame is aria-hidden); motion uses transform and opacity.
const app = document.querySelector("#planner .app");
if (app) {
  const rows = [...app.querySelectorAll(".pl__rows li")];
  const svg = app.querySelector(".plan");
  const pieces = [...svg.querySelectorAll(".plan__piece")];
  const [lamp] = svg.querySelectorAll(".plan__lamp");
  const plants = [...svg.querySelectorAll(".plan__plant")];
  // row order: sofa, bookcase, armchair, plant, coffee table, floor lamp, TV unit, two small plants
  const map = [[pieces[0]], [pieces[2]], [pieces[1]], [plants[0]], [pieces[4]], [lamp], [pieces[3]], [plants[1], plants[2]]];
  const prices = rows.map((r) => Number(r.querySelector("em").textContent.replace(/[^\d.]/g, "")));
  const MAX = 1500;
  const meter = app.querySelector(".pl__meter i");
  const label = app.querySelector(".pl__budget b");
  const eur = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" });
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const all = map.flat();
  let timers = [];

  const bar = app.querySelector(".pl__bar");
  const replay = document.createElement("button");
  Object.assign(replay, { type: "button", className: "pl__replay", textContent: "Replay", tabIndex: -1 });
  bar.append(replay);

  function show(sum) {
    meter.style.setProperty("--k", (sum / MAX).toFixed(4));
    label.textContent = `${eur.format(sum)} of €1,500`;
  }
  function focus(i) {
    app.classList.toggle("is-focus", i !== null);
    all.forEach((el) => el.classList.toggle("is-hot", i !== null && map[i].includes(el)));
    rows.forEach((r, j) => r.classList.toggle("is-on", j === i));
  }
  function play() {
    timers.forEach(clearTimeout);
    timers = [];
    focus(null);
    if (reduced.matches) return show(prices.reduce((a, b) => a + b, 0));
    // jump to the hidden state without transitions, then let each row and its pieces arrive
    app.classList.remove("is-seq");
    rows.forEach((r) => { r.style.opacity = 0; r.style.transform = "translateY(6px)"; });
    all.forEach((el) => { el.style.opacity = 0; el.style.transform = "scale(0.8)"; });
    show(0);
    void app.offsetWidth;
    app.classList.add("is-seq");
    let sum = 0;
    rows.forEach((row, i) => timers.push(setTimeout(() => {
      sum += prices[i];
      row.style.opacity = row.style.transform = "";
      map[i].forEach((el) => { el.style.opacity = el.style.transform = ""; });
      rows.forEach((r, j) => r.classList.toggle("is-on", j === i));
      show(sum);
    }, 200 + i * 170)));
    timers.push(setTimeout(() => rows.forEach((r, j) => r.classList.toggle("is-on", j === 0)), 200 + rows.length * 170 + 500));
  }

  rows.forEach((row, i) => {
    row.addEventListener("pointerenter", () => focus(i));
    row.addEventListener("pointerleave", () => focus(null));
  });
  replay.addEventListener("click", play);
  new IntersectionObserver((entries, seen) => {
    if (entries.some((e) => e.isIntersecting)) { play(); seen.disconnect(); }
  }, { threshold: 0.4 }).observe(app);
}
