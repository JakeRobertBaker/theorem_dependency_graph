from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from theorem_dependency_graph.layout import compute_layout
from theorem_dependency_graph.renderer import (
    _measure_nodes,
    _require_command,
    build_picture,
    load_spec,
    render_graph,
)


ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "graphs" / "companion_to_analysis_ch_1_to_3_graph.md"


class RendererTests(unittest.TestCase):
    def test_markdown_headings_supply_node_content_and_order(self) -> None:
        spec = load_spec(SPEC_PATH)

        self.assertEqual(
            [node.identifier for node in spec.nodes], ["SUP", "MVI", "FA", "IVT"]
        )
        self.assertEqual(spec.nodes[0].title, "Supremum principle")
        self.assertIn("then $A$ has a supremum.", spec.nodes[0].statement)
        self.assertNotIn("\n", spec.nodes[0].statement)
        self.assertEqual(
            spec.nodes[0].layout_options,
            {"elk.partitioning.partition": 0},
        )
        self.assertEqual(
            spec.edges[0].label, r"Theorem 3.7\\Exercises 3.9 or 3.10"
        )

    def test_variants_share_nodes_and_bounds_but_have_different_edges(self) -> None:
        spec = load_spec(SPEC_PATH)
        geometry = compute_layout(spec)
        minimal = build_picture(spec, "minimal", geometry).code()
        full = build_picture(spec, "full", geometry).code()

        for node in spec.nodes:
            self.assertIn(node.title, minimal)
            self.assertIn(node.title, full)
        self.assertIn("use as bounding box", minimal)
        self.assertIn("use as bounding box", full)
        self.assertNotIn("Theorem 3.15", minimal)
        self.assertIn("Theorem 3.15", full)

    def test_elk_returns_cubic_routes_and_separates_reciprocal_edges(self) -> None:
        spec = load_spec(SPEC_PATH)
        geometry = compute_layout(spec)

        self.assertEqual(len(geometry.nodes), len(spec.nodes))
        self.assertEqual(len(geometry.edges), len(spec.edges))
        for edge in geometry.edges:
            self.assertTrue(edge.spline)
            self.assertEqual((len(edge.points) - 1) % 3, 0)

        # FA -> SUP and SUP -> FA use distinct ports and curves.
        forward = geometry.edges[0]
        reverse = geometry.edges[1]
        self.assertNotEqual(forward.points[0], reverse.points[-1])
        self.assertNotEqual(forward.points[-1], reverse.points[0])

    def test_overlay_labels_avoid_theorem_nodes(self) -> None:
        spec = _measure_nodes(load_spec(SPEC_PATH), _require_command("latexmk"))
        geometry = compute_layout(spec)

        for edge, edge_geometry in zip(spec.edges, geometry.edges, strict=True):
            self.assertIsNotNone(edge_geometry.label_center, edge.label)
            x, y = edge_geometry.label_center
            lines = edge.label.split(r"\\")
            width = max(map(len, lines)) * spec.layout.label_char_width
            width += 2 * spec.layout.label_padding[0]
            height = len(lines) * spec.layout.label_line_height
            height += 2 * spec.layout.label_padding[1]
            for node in geometry.nodes.values():
                separated = (
                    x + width / 2 <= node.center[0] - node.size[0] / 2
                    or x - width / 2 >= node.center[0] + node.size[0] / 2
                    or y + height / 2 <= node.center[1] - node.size[1] / 2
                    or y - height / 2 >= node.center[1] + node.size[1] / 2
                )
                self.assertTrue(separated, f"{edge.source} -> {edge.target}")

    def test_latex_measurement_enlarges_nodes_for_tall_content(self) -> None:
        spec = load_spec(SPEC_PATH)
        tall_statement = (
            r"\begin{itemize}"
            + "".join(rf"\item Hypothesis {index}." for index in range(12))
            + r"\end{itemize}"
        )
        tall_node = replace(spec.nodes[0], statement=tall_statement)
        tall_spec = replace(spec, nodes=(tall_node, *spec.nodes[1:]))
        measured = _measure_nodes(tall_spec, _require_command("latexmk"))

        self.assertGreater(measured.nodes[0].size[1], tall_node.size[1])
        self.assertEqual(measured.nodes[0].size[0], tall_node.size[0])
        # MVI's local enumitem options keep its three hypotheses compact enough
        # to fit the configured minimum height.
        self.assertEqual(measured.nodes[1].size, spec.nodes[1].size)

    def test_manual_backend_remains_available(self) -> None:
        source = """
[graph]
name = "manual-example"
variants = ["all"]
bounds = [-2, -2, 2, 2]

[[nodes]]
id = "a"
position = [-1, 0]
title = "A"
statement = '''$A$.'''

[[nodes]]
id = "b"
position = [1, 0]
title = "B"
statement = '''$B$.'''

[[edges]]
source = "a"
target = "b"
label = "proof"
start_offset = [0.5, 0]
end_offset = [-0.5, 0]
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.toml"
            path.write_text(source)
            spec = load_spec(path)
            geometry = compute_layout(spec)

        self.assertEqual(geometry.bounds, (-2.0, -2.0, 2.0, 2.0))
        self.assertEqual(geometry.nodes["a"].center, (-1.0, 0.0))
        self.assertEqual(geometry.edges[0].points, ((-0.5, 0.0), (0.5, 0.0)))

    def test_markdown_and_toml_build_the_same_model(self) -> None:
        toml_source = """
[graph]
name = "equivalent"
variants = ["all"]
bounds = [-2, -2, 2, 2]

[[nodes]]
id = "a"
position = [-1, 0]
title = "Theorem A"
statement = '''For every $x$, there is a $y$.'''

[[nodes]]
id = "b"
position = [1, 0]
title = "Theorem B"
statement = '''Every $y$ has the desired property.'''

[[edges]]
source = "a"
target = "b"
label = '''Lemma 1\\\\Theorem 2'''
"""
        markdown_source = """---
schema: theorem-dependency-graph/v1
graph:
  name: equivalent
  variants: [all]
  bounds: [-2, -2, 2, 2]
nodes:
  a:
    position: [-1, 0]
  b:
    position: [1, 0]
edges:
  - source: a
    target: b
    label: [Lemma 1, Theorem 2]
---

# Theorem A {#a}

For every $x$, there is a $y$.

# Theorem B {#b}

Every $y$ has the desired property.
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            toml_path = root / "graph.toml"
            markdown_path = root / "graph.md"
            toml_path.write_text(toml_source)
            markdown_path.write_text(markdown_source)

            self.assertEqual(load_spec(toml_path), load_spec(markdown_path))

    def test_markdown_heading_requires_a_stable_id(self) -> None:
        source = """---
schema: theorem-dependency-graph/v1
graph:
  variants: [all]
  bounds: [-1, -1, 1, 1]
---

# Missing ID

A statement.
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.md"
            path.write_text(source)
            with self.assertRaisesRegex(ValueError, "stable-id"):
                load_spec(path)

    def test_tex_only_writes_both_standalone_documents(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outputs = render_graph(SPEC_PATH, Path(directory), tex_only=True)
            self.assertEqual(len(outputs), 2)
            for output in outputs:
                self.assertTrue(output.exists())
                self.assertIn(r"\documentclass[tikz", output.read_text())
                self.assertIn(r"\usepackage{enumitem}", output.read_text())


if __name__ == "__main__":
    unittest.main()
