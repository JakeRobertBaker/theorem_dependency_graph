from pathlib import Path
import tempfile
import unittest

from theorem_dependency_graph.layout import compute_layout
from theorem_dependency_graph.renderer import build_picture, load_spec, render_graph


ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "graphs" / "companion_to_analysis.toml"


class RendererTests(unittest.TestCase):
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
        spec = load_spec(SPEC_PATH)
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

    def test_tex_only_writes_both_standalone_documents(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outputs = render_graph(SPEC_PATH, Path(directory), tex_only=True)
            self.assertEqual(len(outputs), 2)
            for output in outputs:
                self.assertTrue(output.exists())
                self.assertIn(r"\documentclass[tikz", output.read_text())


if __name__ == "__main__":
    unittest.main()
