"""Reusable TikZ theorem dependency graph renderer."""

from theorem_dependency_graph.layout import compute_layout
from theorem_dependency_graph.model import load_spec
from theorem_dependency_graph.renderer import render_graph

__all__ = ["compute_layout", "load_spec", "render_graph"]
