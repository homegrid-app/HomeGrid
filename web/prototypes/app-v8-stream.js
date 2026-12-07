// app-v8 loading moment: v8's particle ring runs over the view while the room is planned and its
// 3D models load, then the particles settle onto the real plan outline and dissolve as the
// furniture drops in (the ledger waits for "stream-landed", see app-proto.js).
import { createSwarm } from "./v8-swarm.js";

const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const stage = document.getElementById("stage");
const bar = stage && stage.querySelector(".stage-bar");

if (!reduce && stage) {
  const canvas = document.createElement("canvas");
  canvas.className = "stream"; canvas.hidden = true; canvas.setAttribute("aria-hidden", "true");
  stage.append(canvas);
  const place = () => { canvas.style.top = `${bar.offsetHeight}px`; };
  place();
  const swarm = createSwarm(canvas, { reduce: false, count: innerWidth < 700 ? 6000 : 10000, contained: true });
  if (!swarm) canvas.remove();
  else {
    const { U } = swarm;
    const MIN_RING = 900, MAX_WAIT = 3200; // ms: the ring always reads as a moment, never as a stall
    let raf = 0, prev = 0, t0 = performance.now(), ring = 1, target = 1;
    let phase = "idle", startedAt = 0, lastPlanAt = -1e9, landed = true, outTimer = 0;
    window.hgStream = { active: false };

    function edgesFrom({ room, placements }) {
      const k = 1 / Math.max(room.width, room.depth), e = [];
      const P = (x, y) => [(x - room.width / 2) * k, (room.depth / 2 - y) * k];
      const rect = (x, y, w, d) => { const a = P(x, y), b = P(x + w, y), c = P(x + w, y + d), q = P(x, y + d); e.push([...a, ...b], [...b, ...c], [...c, ...q], [...q, ...a]); };
      rect(0, 0, room.width, room.depth); rect(0, 0, room.width, room.depth); // walls twice: brighter
      for (const p of placements) rect(p.x, p.y, p.footprint_width, p.footprint_depth);
      return e;
    }

    function frame(now) {
      const dt = Math.min(.05, (now - prev) / 1000); prev = now;
      const t = (now - t0) / 1000;
      ring += (target - ring) * (1 - Math.exp(-dt * (phase === "snap" ? 9 : 3.2)));
      U.uW.value[0] = ring; U.uW.value[1] = 1 - ring;
      U.uTime.value = t;
      U.uIntro.value = Math.min(1, U.uIntro.value + dt * 1.6);
      U.uAgit.value *= 1 - dt * 1.5;
      U.uGain.value = .8;
      swarm.render();
      if (!landed && target === 0 && ring < .08) land();
      raf = requestAnimationFrame(frame);
    }

    function begin(fast) {
      place(); swarm.layout();
      clearTimeout(outTimer);
      canvas.classList.remove("out");
      canvas.hidden = false; swarm.layout(); swarm.render(); // paint before the first rAF: no blank frame
      landed = false; window.hgStream.active = true;
      startedAt = performance.now();
      phase = fast ? "snap" : "ring";
      if (!fast) { target = 1; if (ring < .5) { ring = 1; U.uIntro.value = 0; } } // a fresh ring grows from the centre
      U.uAgit.value = 1;
      if (!raf) { prev = performance.now(); raf = requestAnimationFrame(frame); }
    }

    function land() {
      landed = true; window.hgStream.active = false;
      dispatchEvent(new Event("stream-landed"));
      canvas.classList.add("out");
      outTimer = setTimeout(() => { canvas.hidden = true; cancelAnimationFrame(raf); raf = 0; }, 560);
    }

    // settle onto the plan once the answer is in and the 3D models are ready (or the wait is capped)
    function settle() {
      const waited = performance.now() - startedAt;
      const ready = !window.viewerInfo || window.viewerInfo.done;
      if (phase === "ring" && ((waited < MIN_RING) || (!ready && waited < MAX_WAIT))) { setTimeout(settle, 60); return; }
      target = 0;
    }

    const fastNow = () => document.getElementById("quick")?.checked || performance.now() - lastPlanAt < 8000;
    // every request (first load, "Plan the room", shuffle) sets body.busy in ../app.js
    let busy = document.body.classList.contains("busy");
    if (busy) begin(false); // the first plan may already be in flight when this module runs
    new MutationObserver(() => {
      const now = document.body.classList.contains("busy");
      if (now && !busy) begin(fastNow());
      busy = now;
    }).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    addEventListener("layout", () => {
      if (landed) return; // a layout without a request in flight (e.g. redraw)
      swarm.setPlan(edgesFrom(window.lastLayout));
      lastPlanAt = performance.now();
      settle();
    });
    // a failed request ends the moment without a plan
    new MutationObserver(() => {
      if (!landed && document.getElementById("status").classList.contains("error")) { target = 1; land(); }
    }).observe(document.getElementById("status"), { attributes: true, attributeFilter: ["class"] });
    new ResizeObserver(() => { place(); swarm.layout(); }).observe(stage);
  }
}
