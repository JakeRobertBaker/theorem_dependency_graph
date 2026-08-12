from pathlib import Path
import tempfile
import unittest

from theorem_dependency_graph.renderer import build_picture, load_spec, render_graph


ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "graphs" / "companion_to_analysis.toml"


class RendererTests(unittest.TestCase):
    def test_variants_share_nodes_and_bounds_but_have_different_edges(self) -> None:
        spec = load_spec(SPEC_PATH)
        minimal = build_picture(spec, "minimal").code()
        full = build_picture(spec, "full").code()

        for node in spec.nodes:
            self.assertIn(node.title, minimal)
            self.assertIn(node.title, full)
        self.assertIn("use as bounding box", minimal)
        self.assertIn("use as bounding box", full)
        self.assertNotIn("Theorem 3.15", minimal)
        self.assertIn("Theorem 3.15", full)

    def test_tex_only_writes_both_standalone_documents(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outputs = render_graph(SPEC_PATH, Path(directory), tex_only=True)
            self.assertEqual(len(outputs), 2)
            for output in outputs:
                self.assertTrue(output.exists())
                self.assertIn(r"\documentclass[tikz", output.read_text())


if __name__ == "__main__":
    unittest.main()
