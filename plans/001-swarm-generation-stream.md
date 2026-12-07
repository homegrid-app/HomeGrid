# 001 — Add the v8 particle stream as the generation moment in app-v8

- **Status**: DONE
- **Commit**: n/a (project is not a git repository; written 2026-12-07)
- **Severity**: HIGH
- **Category**: Missed opportunities / Cohesion
- **Estimated scope**: 2 files edited (`web/prototypes/app-v8.html`, `web/prototypes/app-v8.css`), 1 small module added (`web/prototypes/app-v8-stream.js`), ~120 lines

## Problem

Generating a room in `web/prototypes/app-v8.html` shows only a spinner inside the primary button (`web/app.css:153-154`):

```css
body.busy .btn.primary { position: relative; color: transparent; }
body.busy .btn.primary::after { … animation: spin .7s linear infinite; }
```

The landing page this planner continues (`web/prototypes/v8.html`) is built around a particle swarm that forms a ring, then settles onto the real floor plan. In the app the plan just appears. The handoff from landing to planner loses its signature moment.

## Target

An overlay canvas sits inside the 3D / Plan view area. It plays a short particle sequence each time a plan is generated or shuffled:

1. **Ring**: particles converge into the braided ring. This runs only on the first plan of the session and lasts at least 700 ms, even if the API answers sooner (it answers in about 25 ms).
2. **Plan**: particles flow onto the walls and furniture outlines of the answer. The ring→plan blend uses the swarm weight easing `w += (target - w) * (1 - exp(-dt * 3.2))`.
3. **Dissolve**: when the plan outline is reached (about 600 ms after the answer), the canvas opacity falls from 1 to 0 over 500 ms with `cubic-bezier(0.23, 1, 0.32, 1)`. The furniture entrance (plan 002) starts at the same moment, so the particles appear to become the furniture.

**Re-roll fast path.** On a shuffle within 8 s of the previous plan (the same rule as `app-proto.js`'s `fast`), skip the ring. Particles snap from the old outline to the new one in 250 ms, then dissolve over 250 ms.

**Reduced motion.** With `prefers-reduced-motion: reduce`, never create the canvas.

**Particle count.** 6,000 particles below 700 px viewport width, 10,000 above. Render only while the sequence runs, then stop the rAF loop.

## Repo conventions to follow

- **Reuse the existing engine.** `web/prototypes/v8-swarm.js` exports `createSwarm(canvas, { reduce, count, contained: true })`. With `contained: true` it sizes itself to the canvas. `web/prototypes/v9.html` (bottom module script) is the exemplar: it drives `U.uW.value[0]` (ring) and `U.uW.value[1]` (plan), `U.uIntro`, `U.uTime` and `U.uGain`, and calls `swarm.setPlan(edges)`.
- **Edge builder.** Copy `planEdges` from `v9.html` (the `rect(...)` helper), but feed it the live answer instead of `HG.plan`:
  - room size: `window.lastLayout.room.width` and `.depth`;
  - pieces: `window.lastLayout.placements[i].x`, `.y`, `.footprint_width`, `.footprint_depth`.
- **Easing token.** The repo-wide ease-out is `--out: cubic-bezier(0.23, 1, 0.32, 1)` (`web/prototypes/kit.css:5`).

## Steps

1. Create `web/prototypes/app-v8-stream.js` (an ES module). It does the following:
   - Imports `createSwarm` from `./v8-swarm.js`.
   - Exits immediately if `matchMedia("(prefers-reduced-motion: reduce)").matches`.
   - Creates `<canvas class="stream" aria-hidden="true">` and appends it to `#stage`, absolutely positioned to cover the area below `.stage-bar`.
   - Listens for `submit` on `#form` and `click` on `#shuffle`. Either one starts phase "ring", or phase "plan" directly when on the fast path. It records `startedAt = performance.now()`.
   - Listens for the window `layout` event (fired by `../app.js` after each answer) and does three things:
     - calls `swarm.setPlan(edgesFrom(window.lastLayout))`;
     - switches the target to plan once `performance.now() - startedAt >= 700` on the first plan (use a timeout for the remainder);
     - after the plan blend reaches `U.uW.value[1] > 0.92`, adds class `out` to the canvas and dispatches `new CustomEvent("stream-landed")` on `window`.
   - Removes `out` and hides the canvas on `transitionend`, then cancels its rAF loop.
2. In `app-v8.html`, add `<script type="module" src="app-v8-stream.js"></script>` after the `../viewer.js` module tag.
3. In `app-v8.css`, add:

   ```css
   .stage { position: relative; }
   .stream { position: absolute; left: 0; right: 0; top: 49px; bottom: 0; width: 100%; height: calc(100% - 49px); z-index: 3; pointer-events: none; opacity: 1; transition: opacity 500ms cubic-bezier(0.23, 1, 0.32, 1); }
   .stream.out { opacity: 0; }
   body.ledger-fast .stream { transition-duration: 250ms; }
   ```

   Measure `.stage-bar`'s real height. Replace 49px if it differs.
4. Pass `uGain = 0.8` so the stream reads as light over the dark `#08080C` view, not as a white flash.

## Boundaries

- Do NOT edit `web/app.js`, `web/app.html`, `web/viewer.js` or `web/prototypes/v8-swarm.js`.
- Do NOT change app-v10.
- Do NOT block input: the canvas is `pointer-events: none`, and a new submit mid-sequence restarts from the current weights, never from zero.
- If `createSwarm` returns `null` (no WebGL2), do nothing.

## Verification

- **Mechanical**: serve with `.venv.nosync/bin/python -m homegrid serve --port 8765`, open `/prototypes/app-v8.html`, and check there are no console errors.
- **Feel check**:
  - **First "Plan the room"**: the ring forms, then flows onto the outline of the actual room. The furniture arrives as the dots fade.
  - **Shuffle twice quickly**: there is no ring, only a quick re-trace, and it never feels like waiting.
  - **Shuffle mid-sequence**: the particles redirect without jumping.
  - **Reduced motion**: with it on, there is no canvas at all.
  - **Performance**: the Performance panel shows the rAF loop stopping after the dissolve.
- **Done when**: the stream plays on generate and shuffle, ends idle, and has no layout shift (the canvas is absolutely positioned).
