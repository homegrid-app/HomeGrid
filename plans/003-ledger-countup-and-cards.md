# 003 — Smooth total count-up, meter and product cards in app-v8

- **Status**: TODO
- **Commit**: n/a (not a git repository; written 2026-12-07)
- **Severity**: MEDIUM
- **Category**: Easing & duration / Cohesion
- **Estimated scope**: `web/prototypes/app-proto.js` (~25 lines), `web/prototypes/app-v8.css` (~10 lines)

## Problem

1. **The total jumps.** In `web/prototypes/app-proto.js` (`window.ledger`), the total jumps in discrete steps:

   ```js
   sum += p.item.price;
   total.textContent = euro(Math.round(sum * 100) / 100);
   ```

   The landing (`web/prototypes/kit.js` `countUp`) rolls numbers continuously.

2. **The meter snaps.** `web/app.css` sets `.stat .meter i { transition: transform 180ms … }`. The fill hits each step in 180 ms, then stops, which reads as stutter, not a fill.

3. **The cards are generic.** In `web/app.css`, cards enter with `translateY(6px)` over 220 ms. The landing's hero entrance (`web/prototypes/v8.html` `@keyframes v8-in`) uses translate 14px plus blur 8px→0. The app does not echo that.

## Target

- **Total.** Keep one rAF tween. On every ledger step, retarget it, starting from the current *displayed* value (interruptible, never from zero mid-run). The tween covers the distance in 280 ms with ease-out cubic, `1 - (1 - t)^3`, and formats with the existing `euro()`. At the end, set the exact `data.budget.total`.
  - **Fast path** (`fast` true): 120 ms.
  - **Reduced motion**: set the final value directly.
- **Meter.** In `app-v8.css`:
  ```css
  .stat .meter i { transition: transform 420ms cubic-bezier(0.23, 1, 0.32, 1); }
  body.ledger-fast .stat .meter i { transition-duration: 160ms; }
  ```
  The meter then glides continuously across steps that are 32–110 ms apart.
- **Cards.** In `app-v8.css`:
  ```css
  body.ledger .product:not(.in) { opacity: 0; transform: translate3d(0, 10px, 0); filter: blur(6px); }
  .product { transition: opacity 420ms cubic-bezier(0.23, 1, 0.32, 1), transform 420ms cubic-bezier(0.23, 1, 0.32, 1), filter 420ms cubic-bezier(0.23, 1, 0.32, 1), border-color .2s; }
  body.ledger-fast .product { transition-duration: 160ms; }
  ```
  `filter: blur` on about 12 cards is acceptable. If the Performance panel shows drops on a mid laptop, remove `filter` only.
- **Total colour.** Keep the warm total colour while counting (`body.ledger .stat:first-child b { color: #FFE3D3; }`, already in `app-v8.css`). Add `transition: color 400ms ease-out` to `.stat b` so it cools back smoothly.

## Repo conventions to follow

- **Exemplar.** The `countUp(el, to, { from, dur, fmt })` signature in `web/prototypes/kit.js`. Implement a local retargetable version in `app-proto.js`; `kit.js` is not loaded on the app page.
- **Easing.** `cubic-bezier(0.23, 1, 0.32, 1)`.

## Steps

1. In `app-proto.js`, add `let shown = 0, raf = 0;` and a function `rollTo(el, target, dur)`. It tweens from `shown` to `target`, updates `shown` each frame, and cancels the previous `raf`.
2. In `window.ledger`, replace the `total.textContent = euro(...)` call inside the per-piece timeout with `rollTo(total, sum, fast ? 120 : 280)`. Replace the reset `total.textContent = euro(0)` with `shown = 0`. In the final timeout, call `cancelAnimationFrame(raf)` and set the exact total.
3. Add the CSS above to `app-v8.css`.

## Boundaries

- Do NOT edit `web/app.js` or `web/app.css`.
- Use `app-v8.css` only. app-v10 gets the same treatment only if requested later.

## Verification

- **Feel check**:
  - **Generate**: the total rolls continuously, and the meter glides. The total cools from warm to white at the end.
  - **Re-generate mid-count**: the number reverses or continues from where it is, with no jump to €0.00 while still visible.
  - **Cards**: they resolve from a soft blur like the landing's headline.
- **Done when**: the count, meter and cards are continuous, and the final number equals `data.budget.total` exactly.
