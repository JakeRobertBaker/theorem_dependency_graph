"""Backend-neutral graph geometry and layout engines."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess

from theorem_dependency_graph.model import GraphSpec, Point


@dataclass(frozen=True)
class NodeGeometry:
    center: Point
    size: Point


@dataclass(frozen=True)
class EdgeGeometry:
    points: tuple[Point, ...]
    label_center: Point | None
    spline: bool


@dataclass(frozen=True)
class GraphGeometry:
    bounds: tuple[float, float, float, float]
    nodes: dict[str, NodeGeometry]
    edges: tuple[EdgeGeometry, ...]


def _manual_layout(spec: GraphSpec) -> GraphGeometry:
    if spec.bounds is None:
        raise ValueError("manual layout requires graph bounds")
    nodes = {
        node.identifier: NodeGeometry(center=node.position, size=node.size)
        for node in spec.nodes
        if node.position is not None
    }
    edges: list[EdgeGeometry] = []
    for edge in spec.edges:
        source = nodes[edge.source].center
        target = nodes[edge.target].center
        start = (
            source[0] + edge.start_offset[0],
            source[1] + edge.start_offset[1],
        )
        end = (
            target[0] + edge.end_offset[0],
            target[1] + edge.end_offset[1],
        )
        edges.append(
            EdgeGeometry(
                points=(start, *edge.controls, end),
                label_center=None,
                spline=bool(edge.controls),
            )
        )
    return GraphGeometry(spec.bounds, nodes, tuple(edges))


def _estimate_label_size(spec: GraphSpec, label: str) -> Point:
    lines = label.split(r"\\")
    width = max((len(line) for line in lines), default=0) * spec.layout.label_char_width
    width += 2 * spec.layout.label_padding[0]
    height = len(lines) * spec.layout.label_line_height
    height += 2 * spec.layout.label_padding[1]
    return width, height


def _elk_input(spec: GraphSpec) -> dict[str, object]:
    unit = spec.layout.units_per_cm

    def scaled(value: float) -> str:
        return f"{value * unit:.6f}"

    padding = scaled(spec.layout.padding)
    options = {
        "elk.algorithm": "layered",
        "elk.direction": spec.layout.direction,
        "elk.edgeRouting": spec.layout.edge_routing,
        "elk.layered.edgeRouting.splines.mode": spec.layout.spline_mode,
        "elk.spacing.nodeNode": scaled(spec.layout.node_spacing),
        "elk.layered.spacing.nodeNodeBetweenLayers": scaled(
            spec.layout.layer_spacing
        ),
        "elk.spacing.edgeEdge": scaled(spec.layout.edge_spacing),
        "elk.layered.spacing.edgeEdgeBetweenLayers": scaled(
            spec.layout.edge_spacing
        ),
        "elk.spacing.edgeNode": scaled(spec.layout.edge_node_spacing),
        "elk.layered.spacing.edgeNodeBetweenLayers": scaled(
            spec.layout.edge_node_spacing
        ),
        "elk.padding": (
            f"[top={padding},left={padding},bottom={padding},right={padding}]"
        ),
        "elk.randomSeed": "1",
        "elk.layered.mergeEdges": "false",
        **spec.layout.elk_options,
    }
    children = []
    for node in spec.nodes:
        children.append(
            {
                "id": node.identifier,
                "width": node.size[0] * unit,
                "height": node.size[1] * unit,
                "layoutOptions": node.layout_options or {},
            }
        )
    edges = []
    for index, edge in enumerate(spec.edges):
        raw_edge: dict[str, object] = {
            "id": f"edge-{index}",
            "sources": [edge.source],
            "targets": [edge.target],
            "layoutOptions": edge.layout_options or {},
        }
        if edge.label:
            label_size = _estimate_label_size(spec, edge.label)
            raw_edge["labels"] = [
                {
                    "id": f"edge-{index}-label",
                    "text": edge.label,
                    "width": label_size[0] * unit,
                    "height": label_size[1] * unit,
                }
            ]
        edges.append(raw_edge)
    return {
        "id": "root",
        "layoutOptions": options,
        "children": children,
        "edges": edges,
    }


def _run_elk(graph: dict[str, object]) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("ELK layout requires Node.js; see README.md for setup")
    helper = Path(__file__).with_name("elk_layout.mjs")
    search_roots = (Path.cwd(), helper.parent)
    elk_module = next(
        (
            root / "node_modules" / "elkjs" / "lib" / "elk.bundled.js"
            for origin in search_roots
            for root in (origin.resolve(), *origin.resolve().parents)
            if (root / "node_modules" / "elkjs" / "lib" / "elk.bundled.js").is_file()
        ),
        None,
    )
    if elk_module is None:
        raise RuntimeError(
            "ELK layout requires the elkjs package; run `npm ci` in the project "
            "directory"
        )
    result = subprocess.run(
        [node, str(helper), str(elk_module)],
        input=json.dumps(graph),
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ELK layout failed:\n{result.stderr}")
    return json.loads(result.stdout)


def _elk_layout(spec: GraphSpec) -> GraphGeometry:
    result = _run_elk(_elk_input(spec))
    unit = spec.layout.units_per_cm
    width = float(result["width"])
    height = float(result["height"])

    def point(raw: dict[str, object]) -> Point:
        return (
            (float(raw["x"]) - width / 2) / unit,
            (height / 2 - float(raw["y"])) / unit,
        )

    nodes: dict[str, NodeGeometry] = {}
    for raw_node in result.get("children", []):
        raw_width = float(raw_node["width"])
        raw_height = float(raw_node["height"])
        center = point(
            {
                "x": float(raw_node["x"]) + raw_width / 2,
                "y": float(raw_node["y"]) + raw_height / 2,
            }
        )
        nodes[str(raw_node["id"])] = NodeGeometry(
            center=center,
            size=(raw_width / unit, raw_height / unit),
        )

    raw_edges = {str(edge["id"]): edge for edge in result.get("edges", [])}
    edges: list[EdgeGeometry] = []
    for index, edge in enumerate(spec.edges):
        raw_edge = raw_edges[f"edge-{index}"]
        sections = raw_edge.get("sections", [])
        if len(sections) != 1:
            raise RuntimeError(
                f"ELK returned {len(sections)} sections for edge {index}; "
                "only simple directed edges are supported"
            )
        section = sections[0]
        raw_points = [
            section["startPoint"],
            *section.get("bendPoints", []),
            section["endPoint"],
        ]
        points = tuple(point(raw_point) for raw_point in raw_points)
        spline = spec.layout.edge_routing == "SPLINES"
        if spline and (len(points) - 1) % 3 != 0:
            raise RuntimeError(
                f"ELK returned an invalid cubic spline for edge {index}: "
                f"{len(points)} points"
            )
        raw_labels = raw_edge.get("labels", [])
        label_center = None
        if edge.label and raw_labels:
            raw_label = raw_labels[0]
            label_center = point(
                {
                    "x": float(raw_label["x"]) + float(raw_label["width"]) / 2,
                    "y": float(raw_label["y"]) + float(raw_label["height"]) / 2,
                }
            )
        edges.append(EdgeGeometry(points, label_center, spline))

    return GraphGeometry(
        bounds=(
            -width / (2 * unit),
            -height / (2 * unit),
            width / (2 * unit),
            height / (2 * unit),
        ),
        nodes=nodes,
        edges=tuple(edges),
    )


def compute_layout(spec: GraphSpec) -> GraphGeometry:
    """Compute one full-graph layout to be shared by all visibility variants."""
    if spec.layout.backend == "manual":
        return _manual_layout(spec)
    if spec.layout.backend == "elk-layered":
        return _elk_layout(spec)
    raise ValueError(f"unsupported layout backend: {spec.layout.backend}")
