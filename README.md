# Theorem dependency graph renderer

This UV project turns reusable TOML graph specifications into standalone TikZ
source and responsive SVGs. TikZ typesets the mathematics, so theorem nodes can
contain normal LaTeX math instead of relying on Mermaid's label renderer. The
default automatic backend uses ELK Layered for node placement, ports, labelled
edge routing, and cubic splines; a fixed-coordinate manual backend remains
available for graphs that need exact art direction.

The Companion to Analysis graph is defined in
`graphs/companion_to_analysis.toml`. ELK lays out the complete edge superset
once, then the renderer hides edges that do not belong to a variant. The
`minimal` and `full` outputs therefore have identical nodes, routes, labels, and
canvas bounds—as though arrows had simply been disabled in the full graph.

## Render

Install the pinned ELK JavaScript dependency and the Python environment:

```bash
npm ci
uv sync
```

Automatic layout requires Node.js. The SVG build also requires `latexmk`,
`dvisvgm`, and the TeX packages `pgf` and `standalone`. With TeX Live in user
mode, the packages can be installed with:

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

- `[graph]`: output name, variants, layout/routing backends, and TikZ options;
- `[layout]`: automatic spacing, direction, route shape, and sizing controls;
- `[styles]`: shared TikZ options for theorem nodes, arrows, and edge labels;
- `[[nodes]]`: stable IDs, titles, full statements, and optional style/layout
  overrides;
- `[[edges]]`: source/target IDs, labels, variant membership, and optional
  style/layout overrides.

To add a theorem, add one `[[nodes]]` entry and its `[[edges]]` entries. No
coordinates or control points are needed with ELK. An edge with no `variants` is
included in every graph variant.

## Layout architecture

Select the automatic backend with:

```toml
[graph]
layout = "elk-layered"
routing = "elk"

[layout]
direction = "DOWN"       # DOWN, RIGHT, UP, or LEFT
edge_routing = "SPLINES" # SPLINES, ORTHOGONAL, or POLYLINE
label_placement = "elk"   # "overlay" gives a more compact canvas
node_size = [7.5, 3.8]    # centimetres; keep in sync with the TikZ node style
node_spacing = 2.2
layer_spacing = 3.0
```

The portable settings cover common graph-wide choices. For deeper architecture
control, arbitrary ELK options can be attached at graph, node, or edge scope:

```toml
[layout.elk_options]
"elk.partitioning.activate" = true

[[nodes]]
id = "foundation"
title = "Foundation"
statement = '''...'''

[nodes.layout_options]
"elk.partitioning.partition" = 0
```

Partitions are useful semantic ordering hints: in a downward graph, lower
partition numbers appear earlier. They do not prescribe coordinates. Other ELK
Layered options can be passed through in the same way. A node can override the
default layout box with `size = [width, height]`; increase it when its TikZ text
needs more room.

With `label_placement = "elk"`, edge-label boxes participate in ELK layout and
reserve routing space. Use `"overlay"` for dense browser diagrams: ELK still
calculates every route, then the renderer samples those paths and places labels
on collision-free portions without widening the graph for label lanes. The
overlay collision pass considers the full edge set, so variant geometry remains
identical.

For fully manual layout, use `layout = "manual"`, `routing = "manual"`, provide
`graph.bounds` and a `position` for every node, then use edge `start_offset`,
`end_offset`, and either zero or two absolute `controls`. Manual path labels can
use TikZ path-relative `label_options` such as `above`, `sloped`, and `pos=0.5`.

## Development

```bash
uv run python -m unittest discover -s tests
uv build
```
