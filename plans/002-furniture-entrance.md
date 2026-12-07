# 002 — Furniture enters the room in ledger order (3D and Plan) in app-v8

- **Status**: DONE
- **Commit**: n/a (not a git repository; written 2026-12-07)
- **Severity**: HIGH
- **Category**: Physicality & origin / Missed opportunities
- **Estimated scope**: `web/viewer.js` (~30 lines, opt-in only), `web/prototypes/app-proto.js` (~5 lines), `web/prototypes/app-v8.css` (~15 lines)

## Problem

1. **3D: furniture pops in.** In `web/viewer.js:437` `show(data)`, the old content is removed and every piece is added in the same frame:

   ```js
   const spot = new THREE.Group();
   spot.position.set((p.x + p.footprint_width / 2) / 100, p.elevation / 100, (p.y + p.footprint_depth / 2) / 100);
   …
   current.add(spot);
   ```

   The ledger reveal (`web/prototypes/app-proto.js`, `window.ledger`) lights pieces one by one in the list and on the Plan view. The 3D view, which is the default tab, shows everything at once, so the two views tell different stories.

2. **Plan: pieces only fade, from 0.18 to 1.** In `web/app.css`:

   ```css
   body.ledger #room .item:not(.in) { opacity: 0.18; }
   .product, #room .item { transition: opacity 220ms cubic-bezier(0.23, 1, 0.32, 1), transform 220ms cubic-bezier(0.23, 1, 0.32, 1); }
   ```

   There is no spatial cue that a piece was *placed*. The lit state is a flat outline (`#room .item::after { outline: 2px solid … }`).

## Target

**3D (opt-in, so `web/app.html` is unchanged).** This applies only when `document.body.dataset.entrance === "drop"`.

- Wrap each `spot` in a `lift` group: `const lift = new THREE.Group(); current.add(lift); lift.add(spot);`.
- Start every lift at `lift.position.y = 0.6` (metres) and `lift.visible = false`.
- On `window` event `ledger-step` (`detail: { index }`):
  - animate that lift's `position.y` from 0.6 to 0 over 520 ms with ease-out quart, `e = 1 - Math.pow(1 - t, 4)`;
  - set `visible = true` at the start.
- No bounce. Critically damped, because nothing the user flung caused it.
- During the drop, show a soft contact shadow scaling from 0.6 to 1: the existing shadow map does this automatically as the piece lowers, so no extra work is needed.
- Run a rAF loop calling `render()` only while at least one lift is animating.
- If a new `show()` arrives, cancel all pending drops and snap them to 0.
- **Fast path**: when `document.body.classList.contains("ledger-fast")`, use a duration of 260 ms and a start height of 0.25.
- **Reduced motion**: no lifts animate. Everything is placed at once.

**Plan view (app-v8 only).**

```css
body.ledger #room .item:not(.in) { opacity: 0; transform: translate3d(0, -10px, 0) scale(.94); }
#room .item { transition: opacity 360ms cubic-bezier(0.23, 1, 0.32, 1), transform 360ms cubic-bezier(0.23, 1, 0.32, 1); }
body.ledger-fast #room .item { transition-duration: 160ms; }
#room .item::after { outline: 0; inset: -3px; border-radius: inherit; padding: 1.5px; background: linear-gradient(110deg, #FF5E1A, #D946EF 50%, #2563EB 80%, #38BDF8); -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor; mask-composite: exclude; opacity: 0; transition: opacity 600ms ease-out; }
#room .item.lit::after { opacity: 1; transition-duration: 80ms; }
```

The lit edge flashes on in 80 ms and decays over 600 ms. That is an asymmetric "charge" like the landing's ledger, which is not possible with a symmetric 300 ms fade.

## Repo conventions to follow

- **Easing.** `--out: cubic-bezier(0.23, 1, 0.32, 1)` (`web/prototypes/kit.css:5`).
- **Gradient.** The gradient stops match `--grad` in `web/prototypes/app-v8.css`.
- **Event source.** In `web/prototypes/app-proto.js`, inside the per-piece `setTimeout` in `window.ledger`, add `dispatchEvent(new CustomEvent("ledger-step", { detail: { index: i } }));`.
- **Reduced motion.** When `reduce` is true, the ledger returns early, so dispatch nothing. The viewer must therefore show pieces at y=0 when `matchMedia("(prefers-reduced-motion: reduce)").matches`.
- **Plan 001.** If plan 001 is done, the first `ledger-step` must not fire before `stream-landed`. In `app-proto.js`, when the `.stream` canvas exists and is not yet `.out`, wait for `stream-landed`, with a 1200 ms safety timeout, before starting the ledger timers.

## Steps

1. In `web/viewer.js` `show()`, create the `lift` wrapper per spot as above. Store the lifts in a module-level array `lifts`. When the opt-in is off, keep `lift.position.y = 0` and `visible = true`, so behaviour is identical to today.
2. Note that `resting` (`web/viewer.js` ~line 524) sets `spot.position.y`. It stays correct because `lift` is a parent offset. Do not change it.
3. Add the `ledger-step` listener and the drop animator to `web/viewer.js`.
4. In `web/prototypes/app-v8.html`, set `<body data-entrance="drop">`.
5. Add the `ledger-step` dispatch to `web/prototypes/app-proto.js`.
6. Add the Plan-view CSS above to `web/prototypes/app-v8.css`.

## Boundaries

- Do NOT change `web/app.html`, and do NOT change the default behaviour of `web/viewer.js` without the opt-in.
- Do NOT animate material opacity: it causes transparency sorting across many GLTF materials.
- Do NOT use scale from 0.

## Verification

- **Mechanical**: open `/app.html` and confirm it behaves exactly as before, with all pieces at once. Open `/prototypes/app-v8.html` and confirm there are no console errors.
- **Feel check**:
  - **Generate, 3D tab**: pieces descend one by one in the same order and rhythm as the total counts up. Nothing appears before its price is added.
  - **Plan tab**: pieces settle down into place, and each edge flashes the gradient and decays.
  - **Rapid shuffle**: drops are short (260 ms) and overlap. No piece is left floating.
  - **Slow motion**: in DevTools, set Animations to 10% (CSS) and confirm the Plan piece scales from 0.94, never from 0.
  - **Reduced motion**: with it on, everything is placed at once, with no motion.
- **Done when**: 3D and Plan both reveal in ledger order, and app.html is unchanged.
