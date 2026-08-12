"""Backend-neutral graph geometry and layout engines."""

from __future__ import annotations

from dataclasses import dataclass
import json
from math import hypot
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
        if edge.label and spec.layout.label_placement == "elk":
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


def _cubic_point(points: tuple[Point, ...], index: int, t: float) -> Point:
    """Evaluate one cubic spline segment."""
    p0, p1, p2, p3 = points[index : index + 4]
    inverse = 1 - t
    return (
        inverse**3 * p0[0]
        + 3 * inverse**2 * t * p1[0]
        + 3 * inverse * t**2 * p2[0]
        + t**3 * p3[0],
        inverse**3 * p0[1]
        + 3 * inverse**2 * t * p1[1]
        + 3 * inverse * t**2 * p2[1]
        + t**3 * p3[1],
    )


def _path_samples(points: tuple[Point, ...], spline: bool) -> list[Point]:
    """Sample a polyline or cubic spline densely enough for label placement."""
    samples: list[Point] = []
    if spline:
        for index in range(0, len(points) - 1, 3):
            segment = [_cubic_point(points, index, step / 20) for step in range(21)]
            samples.extend(segment if not samples else segment[1:])
    else:
        samples.extend(points)
    return samples


def _point_at_fraction(samples: list[Point], fraction: float) -> Point:
    """Interpolate a point at an arc-length fraction of sampled geometry."""

    lengths = [
        hypot(second[0] - first[0], second[1] - first[1])
        for first, second in zip(samples, samples[1:])
    ]
    target = sum(lengths) * fraction
    travelled = 0.0
    for first, second, length in zip(samples, samples[1:], lengths):
        if travelled + length >= target and length:
            ratio = (target - travelled) / length
            return (
                first[0] + ratio * (second[0] - first[0]),
                first[1] + ratio * (second[1] - first[1]),
            )
        travelled += length
    return samples[-1]


def _overlap_area(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> float:
    width = max(0.0, min(first[2], second[2]) - max(first[0], second[0]))
    height = max(0.0, min(first[3], second[3]) - max(first[1], second[1]))
    return width * height


def _place_overlay_labels(
    spec: GraphSpec,
    nodes: dict[str, NodeGeometry],
    edges: list[EdgeGeometry],
) -> list[EdgeGeometry]:
    """Place labels on their paths while avoiding nodes and earlier labels."""
    node_boxes = []
    clearance = 0.15
    for node in nodes.values():
        half_width = node.size[0] / 2 + clearance
        half_height = node.size[1] / 2 + clearance
        node_boxes.append(
            (
                node.center[0] - half_width,
                node.center[1] - half_height,
                node.center[0] + half_width,
                node.center[1] + half_height,
            )
        )

    placed_boxes: list[tuple[float, float, float, float]] = []
    placed_edges: list[EdgeGeometry] = []
    fractions = sorted(
        (step / 20 for step in range(2, 19)), key=lambda value: abs(value - 0.5)
    )
    for edge, geometry in zip(spec.edges, edges, strict=True):
        if not edge.label:
            placed_edges.append(geometry)
            continue
        label_width, label_height = _estimate_label_size(spec, edge.label)
        samples = _path_samples(geometry.points, geometry.spline)
        candidates = []
        for fraction in fractions:
            center = _point_at_fraction(samples, fraction)
            box = (
                center[0] - label_width / 2,
                center[1] - label_height / 2,
                center[0] + label_width / 2,
                center[1] + label_height / 2,
            )
            node_overlap = sum(_overlap_area(box, node) for node in node_boxes)
            label_overlap = sum(_overlap_area(box, label) for label in placed_boxes)
            score = node_overlap * 1_000_000 + label_overlap * 100_000
            score += abs(fraction - 0.5)
            candidates.append((score, center, box))
        _, label_center, label_box = min(candidates, key=lambda candidate: candidate[0])
        placed_boxes.append(label_box)
        placed_edges.append(
            EdgeGeometry(geometry.points, label_center, geometry.spline)
        )
    return placed_edges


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

    if spec.layout.label_placement == "overlay":
        edges = _place_overlay_labels(spec, nodes, edges)

    x_min = -width / (2 * unit)
    y_min = -height / (2 * unit)
    x_max = width / (2 * unit)
    y_max = height / (2 * unit)
    for edge, geometry in zip(spec.edges, edges, strict=True):
        if geometry.label_center is None:
            continue
        label_width, label_height = _estimate_label_size(spec, edge.label)
        x_min = min(x_min, geometry.label_center[0] - label_width / 2)
        y_min = min(y_min, geometry.label_center[1] - label_height / 2)
        x_max = max(x_max, geometry.label_center[0] + label_width / 2)
        y_max = max(y_max, geometry.label_center[1] + label_height / 2)

    return GraphGeometry(
        bounds=(
            x_min,
            y_min,
            x_max,
            y_max,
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
