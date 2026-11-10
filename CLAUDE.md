# Apollo site contributor guide

## Scope

This repository is the no-build organization-root GitHub Pages site for Apollo Theme. Keep edits self-contained here and do not add package managers, external runtime dependencies, analytics, or trackers.

## Source of truth

- `palette/apollo.json` and `palette/apollo-light.json` must remain byte-for-byte identical to the parent canonical palettes.
- `scripts/generate.py` owns `index.html` and every `previews/*.svg` file.
- Run the generator after changing site content or preview data. Never hand-edit generated files.
- Keep the 13 listed `app-<slug>` compatibility anchors and their nested dark/light anchors in `index.html`; only apps with `listed=True` in `scripts/generate.py` appear there.
- Publish exactly 34 preview SVGs, a dark and light pair for every app in `APPS` (listed or not), because external READMEs embed them. Existing `previews/<slug>.svg` files remain the stable dark URLs; light companions use `previews/<slug>-light.svg`.
- `palette/SOURCE.json` is a byte-for-byte copy of the canonical palette pin; `scripts/check.py` reads the expected palette hashes from it.
- Every visual presented as an app interface must remain visibly labeled `SIMULATED PREVIEW`.

## Design constraints

Preserve the Apollo flight console: square rails, exact palette values, local/system monospace, and the palette-to-app signal path. The site shell follows `prefers-color-scheme`, but every app’s Apollo and Apollo Light figures remain visible without JavaScript. Do not introduce gradients, purple, glass effects, rounded-everything, or decorative metrics. In Apollo dark, `#665c54` is ANSI bright black only and must never be normal interface text; Apollo Light defines it as a contrast-safe inactive-text role.

## Verification

Run the complete check before handing work off:

```sh
python3 scripts/check.py
```

The check validates the canonical palette hash, generated drift, semantic app inventory, SVG safety and labels, HTTPS/local URLs, contrast, documentation, and pinned Pages workflow actions.
