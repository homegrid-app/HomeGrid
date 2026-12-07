# Animation plans: app-v8 planner prototype

| # | Title | Severity | Status |
| --- | --- | --- | --- |
| 001 | Add the v8 particle stream as the generation moment | HIGH | DONE |
| 002 | Furniture enters the room in ledger order (3D and Plan) | HIGH | DONE |
| 003 | Smooth total count-up, meter and product cards | MEDIUM | TODO |

**Execution order:** 002, then 001, then 003.

- **002**: makes the 3D view tell the same story as the ledger, and creates the `ledger-step` event.
- **001**: builds the stream on top of 002. It waits for 002's `stream-landed` handshake, as described in plan 002.
- **003**: independent. It touches the same `window.ledger` function as 002, so run it after 002 to avoid conflicts.

**Cleared (already right):**
- The tab indicator: transform and width, 350 ms, `cubic-bezier(0.23, 1, 0.32, 1)`, no transition on the first paint.
- Button press: `scale(.97)`.
- The reduced-motion early return in the ledger.
