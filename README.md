# Theorem dependency graph renderer

This UV project turns reusable Markdown/YAML graph specifications into
standalone TikZ source and responsive SVGs. TikZ typesets the mathematics, so
theorem nodes can contain normal LaTeX math instead of relying on Mermaid's
label renderer. The default automatic backend uses ELK Layered for node
placement, ports, labelled edge routing, and cubic splines; a fixed-coordinate
manual backend remains available for graphs that need exact art direction.

Before ELK runs, LaTeX measures every theorem box using its actual text and
TikZ style. ELK therefore routes against the dimensions that will appear in the
SVG, including statements containing lists or display mathematics; authors do
not need to estimate a new node height after editing theorem text.

The Companion to Analysis graph is defined in
`graphs/companion_to_analysis_ch_1_to_3_graph.md`. ELK lays out the complete
edge superset once, then the renderer hides edges that do not belong to a
variant. The `minimal` and `full` outputs therefore have identical nodes,
routes, labels, and canvas bounds—as though arrows had simply been disabled in
the full graph.

## Render

Install the pinned ELK JavaScript dependency and the Python environment:

```bash
npm ci
uv sync
```

Automatic layout requires Node.js, and accurate node measurement requires
`latexmk` plus the TeX packages `pgf` and `enumitem`. SVG builds additionally
require `dvisvgm` and the `standalone` package. With TeX Live in user mode, the
packages can be installed with:

```bash
tlmgr init-usertree
tlmgr --usermode install pgf standalone enumitem
```

Render every variant to the default `build/` directory:

```bash
uv run theorem-dependency-graph \
  graphs/companion_to_analysis_ch_1_to_3_graph.md
```

Render one variant or publish directly into an MkDocs asset directory:

```bash
uv run theorem-dependency-graph \
  graphs/companion_to_analysis_ch_1_to_3_graph.md \
  --variant minimal \
  --output-dir ~/jakerobertbaker.github.io/docs/assets/images/theorem-dependencies
```

Use `--tex-only` when only TikZ source is needed, or `--keep-pdf` to retain a
PDF beside each SVG.

## Reuse and extension

Copy the Markdown file in `graphs/` to start an unrelated graph. It contains:

- YAML front matter for graph, layout, style, node, and edge metadata;
- one level-one heading per theorem in the form
  `# Theorem name {#stable-id}`;
- the full theorem statement beneath its heading, using normal LaTeX math.

The heading order determines node order. The stable ID connects headings to
node metadata and edge endpoints; it is never displayed. To add a theorem, add
a heading and statement, optionally add metadata under `nodes`, and add its
entries under `edges`. No coordinates or control points are needed with ELK.
An edge with no `variants` is included in every graph variant.

Edge labels accept either one string or a YAML list. Lists are rendered on
separate lines without requiring escaped TeX syntax:

```yaml
edges:
  - source: FA
    target: SUP
    label: [Theorem 3.7, Exercises 3.9 or 3.10]
    variants: [minimal, full]
```

The earlier `.toml` schema remains supported for existing and fully generated
specifications. Both formats are converted to the same validated graph model.

## Layout architecture

Select the automatic backend with:

```yaml
---
schema: theorem-dependency-graph/v1
graph:
  variants: [minimal, full]
  layout: elk-layered
  routing: elk
layout:
  direction: DOWN         # DOWN, RIGHT, UP, or LEFT
  edge_routing: SPLINES   # SPLINES, ORTHOGONAL, or POLYLINE
  label_placement: elk    # overlay gives a more compact canvas
  node_size: [7.5, 3.8]   # centimetres; match the TikZ node style
  node_spacing: 2.2
  layer_spacing: 3.0
---

# Theorem name {#stable-id}

The full statement, with mathematics such as $a_n \to a$.
```

The portable settings cover common graph-wide choices. For deeper architecture
control, arbitrary ELK options can be attached at graph, node, or edge scope:

```yaml
---
schema: theorem-dependency-graph/v1
graph:
  variants: [all]
  layout: elk-layered
  routing: elk
layout:
  elk_options:
    elk.partitioning.activate: true
nodes:
  foundation:
    partition: 0
---

# Foundation {#foundation}

Every increasing sequence bounded above tends to a limit.
```

Partitions are useful semantic ordering hints: in a downward graph, lower
partition numbers appear earlier. They do not prescribe coordinates. Other ELK
Layered options can be passed through with a node's `layout_options` mapping. A
node can override the default minimum layout box with `size: [width, height]`.
LaTeX measurement automatically enlarges either dimension when the rendered
content needs more room. First-level LaTeX lists use compact spacing and a
smaller left margin by default so theorem statements remain browser-friendly.
The `enumitem` package is available inside statements for local control:

```latex
\begin{itemize}[noitemsep, topsep=1pt, leftmargin=1.25em, labelsep=0.4em]
  \item First hypothesis
  \item Second hypothesis
\end{itemize}
```

When `--tex-only` is used on a machine without `latexmk`, the declared minimum
sizes are used as a fallback.

With `label_placement = "elk"`, edge-label boxes participate in ELK layout and
reserve routing space. Use `"overlay"` for dense browser diagrams: ELK still
calculates every route, then the renderer samples those paths and places labels
on collision-free portions without widening the graph for label lanes. The
overlay collision pass considers the full edge set, so variant geometry remains
identical.

For fully manual layout, use `layout: manual`, `routing: manual`, provide
`graph.bounds` and a `position` for every node, then use edge `start_offset`,
`end_offset`, and either zero or two absolute `controls`. Manual path labels can
use TikZ path-relative `label_options` such as `above`, `sloped`, and `pos=0.5`.

## Development

```bash
uv run python -m unittest discover -s tests
uv build
```
