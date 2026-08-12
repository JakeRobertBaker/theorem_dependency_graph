# Theorem dependency graph renderer

This UV project turns reusable TOML graph specifications into standalone TikZ
source and responsive SVGs. TikZ typesets the mathematics, so theorem nodes can
contain normal LaTeX math instead of relying on Mermaid's label renderer.

The Companion to Analysis graph is defined in
`graphs/companion_to_analysis.toml`. Its `minimal` and `full` variants share the
same canvas and node coordinates; each edge simply declares the variants in
which it is visible.

## Render

The SVG build requires `latexmk`, `dvisvgm`, and the TeX packages `pgf` and
`standalone`. With TeX Live in user mode, the packages can be installed with:

```bash
tlmgr init-usertree
tlmgr --usermode install pgf standalone
```

Render every variant to the default `build/` directory:

```bash
uv run theorem-dependency-graph graphs/companion_to_analysis.toml
```

Render one variant or publish directly into an MkDocs asset directory:

```bash
uv run theorem-dependency-graph graphs/companion_to_analysis.toml \
  --variant minimal \
  --output-dir ~/jakerobertbaker.github.io/docs/assets/images/theorem-dependencies
```

Use `--tex-only` when only TikZ source is needed, or `--keep-pdf` to retain a
PDF beside each SVG.

## Reuse and extension

Copy a file in `graphs/` to start an unrelated graph. A specification contains:

- `[graph]`: output name, variants, fixed canvas bounds, and TikZ options;
- `[styles]`: shared TikZ options for theorem nodes, arrows, and edge labels;
- `[[nodes]]`: stable IDs, explicit coordinates, titles, full statements, and
  optional per-node styling;
- `[[edges]]`: source/target IDs, labels, variant membership, boundary offsets,
  optional Bezier control points, and label placement.

Node positions never depend on the selected variant. To add a theorem, add one
`[[nodes]]` entry and its `[[edges]]` entries. Straight edges omit `controls`;
curved edges use exactly two absolute control points. An edge with no `variants`
is included in every graph variant.
