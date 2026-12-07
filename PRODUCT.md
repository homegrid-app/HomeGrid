# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Unchanged and binding: Python standard-library HTTP server (`homegrid/server.py`) serving vanilla HTML/CSS/JavaScript from `web/`, with vendored three.js (`web/vendor/three`). No frontend framework or build step.

## Users

People furnishing a real room at home. They know the room's measurements, type, doors and windows, and a budget, and want a furnished layout made of products they can actually buy.

## Product Purpose

HomeGrid generates a furnished room layout automatically from a room description: it chooses real IKEA Italia products within budget, places them without overlaps inside the walls, adds lamps and plants, and proposes wall and furniture colours. Success means the user leaves with a plausible, buyable layout that respects their space and budget.

## Positioning

- Automatic generation: placements come from HomeGrid's own neural network trained on ProcTHOR-10K, not manual drag-and-drop.
- Real products and budget: only real IKEA Italia products with real prices, constrained by a total and per-item budget.
- Colour and contrast: wall colour and furniture palette chosen with contrast checks.

## Operating Context

The user enters room size, room type, openings (doors, windows), budget and palette preferences, then generates, reshuffles positions, or picks furniture manually. Results are reviewed across plan view, isometric 3D, the four wall elevations, and a 3D viewer using real IKEA models (available for 407 of 460 products).

## Capabilities and Constraints

- Rectangular rooms only; non-rectangular rooms are not supported.
- Floor colour is not configurable.
- Catalog is a local copy of IKEA Italia data (`data/catalog.ikea.json`), refreshed via `python -m homegrid fetch`; a sample catalog is the fallback.
- **Binding requirement: English only.** Every user-facing string is English, with zero Italian: page copy, headings, buttons, labels, placeholders, tooltips, `aria-label` and `title` attributes, alt text, status and loading messages, error messages (client and API), warnings and skip reasons. Catalog product names are shown by their IKEA family name only (the Italian description after " - " is never displayed). Any new or changed string must be English before it ships.

## Evidence on Hand

- Real product catalog and 3D models from IKEA Italia (`data/`).
- Trained model (`data/model.json`) and ProcTHOR-10K-derived training data (9009 rooms).
- No testimonials, users, or usage metrics exist; do not fabricate them.

## Product Principles

1. Every suggested item must be real, priced, and buyable.
2. The budget is a hard constraint, not a hint.
3. Generate first, let the user adjust after.
4. Layouts must be physically valid: inside walls, no overlaps, clear of doors and windows.
