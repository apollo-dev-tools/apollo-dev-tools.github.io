# Apollo site contributor guide

## Scope

This repository is the no-build organization-root GitHub Pages site for Apollo Theme. Keep edits self-contained here and do not add package managers, external runtime dependencies, analytics, or trackers.

## Source of truth

- `palette/apollo.json` and `palette/apollo-light.json` must remain byte-for-byte identical to the canonical palettes in https://github.com/apollo-dev-tools/apollo-palette.
- `scripts/generate.py` owns `index.html` and every `previews/*.svg` file.
- Run the generator after changing site content or preview data. Never hand-edit generated files.
- Keep the 17 `app-<slug>` compatibility anchors and their nested dark/light anchors in `index.html`, one per app in `APPS`.
- Every app lives in a top-level folder of the monorepo https://github.com/apollo-dev-tools/apollo-theme. Port links point to `tree/main/<slug>`, `blob/main/<slug>/README.md`, and `releases?q=<slug>` (GitHub release search is word-based, so `<slug>-v` matches nothing). Links to `apollo-dev-tools/<name>` may only name `apollo-theme`, `apollo-dev-tools.github.io`, `apollo-palette`, or `apollo-app` (the logo source); `scripts/check.py` rejects any other repository.
- Publish exactly 34 preview SVGs, a dark and light pair for every app in `APPS`, because external READMEs embed them. Existing `previews/<slug>.svg` files remain the stable dark URLs; light companions use `previews/<slug>-light.svg`.
- `palette/SOURCE.json` is a byte-for-byte copy of the canonical palette pin (apollo-palette repository and commit); `scripts/check.py` reads the expected palette hashes from it.
- `assets/logo.svg` is embedded by the READMEs of this repository, apollo-theme, and apollo-palette; keep its path stable.
- Every visual presented as an app interface must remain visibly labeled `SIMULATED PREVIEW`.

## Design constraints

Preserve the Apollo flight console: square rails, exact palette values, local/system monospace, and the palette-to-app signal path. The site shell follows `prefers-color-scheme`, but every app’s Apollo and Apollo Light figures remain visible without JavaScript. Do not introduce gradients, purple, glass effects, rounded-everything, or decorative metrics. In Apollo dark, `#665c54` is ANSI bright black only and must never be normal interface text; Apollo Light defines it as a contrast-safe inactive-text role.

## Verification

Run the complete check before handing work off:

```sh
python3 scripts/check.py
```

The check validates the canonical palette hash, generated drift, semantic app inventory, SVG safety and labels, HTTPS/local URLs, contrast, documentation, and pinned Pages workflow actions.
