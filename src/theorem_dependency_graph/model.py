"""TOML schema and validated graph specification models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib
from typing import Any


Point = tuple[float, float]
OptionValue = str | bool | int | float
LayoutOptions = dict[str, OptionValue]


@dataclass(frozen=True)
class LayoutSpec:
    backend: str
    routing: str
    node_size: Point
    padding: float
    node_spacing: float
    layer_spacing: float
    edge_spacing: float
    edge_node_spacing: float
    direction: str
    edge_routing: str
    spline_mode: str
    label_placement: str
    units_per_cm: float
    label_char_width: float
    label_line_height: float
    label_padding: Point
    elk_options: LayoutOptions


@dataclass(frozen=True)
class NodeSpec:
    identifier: str
    position: Point | None
    size: Point
    title: str
    statement: str
    options: str = ""
    layout_options: LayoutOptions | None = None


@dataclass(frozen=True)
class EdgeSpec:
    source: str
    target: str
    label: str
    variants: frozenset[str]
    start_offset: Point = (0.0, 0.0)
    end_offset: Point = (0.0, 0.0)
    controls: tuple[Point, ...] = ()
    options: str = ""
    label_options: str = ""
    layout_options: LayoutOptions | None = None


@dataclass(frozen=True)
class GraphSpec:
    name: str
    title: str
    variants: tuple[str, ...]
    bounds: tuple[float, float, float, float] | None
    tikz_options: str
    node_options: str
    edge_options: str
    label_options: str
    layout: LayoutSpec
    nodes: tuple[NodeSpec, ...]
    edges: tuple[EdgeSpec, ...]


def _pair(value: Any, context: str) -> Point:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{context} must contain exactly two numbers")
    return float(value[0]), float(value[1])


def _options(value: Any, context: str) -> LayoutOptions:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be a TOML table")
    options: LayoutOptions = {}
    for key, option in value.items():
        if not isinstance(option, (str, bool, int, float)):
            raise ValueError(f"{context}.{key} must be a scalar value")
        options[str(key)] = option
    return options


def load_spec(path: Path) -> GraphSpec:
    """Load and validate a TOML graph specification."""
    with path.open("rb") as file:
        data = tomllib.load(file)

    graph = data.get("graph", {})
    styles = data.get("styles", {})
    layout_data = data.get("layout", {})
    variants = tuple(str(value) for value in graph.get("variants", ()))
    if not variants or len(set(variants)) != len(variants):
        raise ValueError("graph.variants must contain unique variant names")

    layout_backend = str(graph.get("layout", "manual"))
    routing_backend = str(
        graph.get("routing", "elk" if layout_backend == "elk-layered" else "manual")
    )
    supported = {("manual", "manual"), ("elk-layered", "elk")}
    if (layout_backend, routing_backend) not in supported:
        raise ValueError(
            "supported layout/routing combinations are manual/manual and "
            "elk-layered/elk"
        )

    raw_bounds = graph.get("bounds")
    bounds: tuple[float, float, float, float] | None = None
    if raw_bounds is not None:
        if not isinstance(raw_bounds, list) or len(raw_bounds) != 4:
            raise ValueError("graph.bounds must be [x_min, y_min, x_max, y_max]")
        bounds = tuple(float(value) for value in raw_bounds)  # type: ignore[assignment]
        if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
            raise ValueError("graph.bounds minima must be smaller than maxima")
    if layout_backend == "manual" and bounds is None:
        raise ValueError("graph.bounds is required for the manual layout backend")

    default_node_size = _pair(
        layout_data.get("node_size", [7.5, 3.7]), "layout.node_size"
    )
    if min(default_node_size) <= 0:
        raise ValueError("layout.node_size values must be positive")

    layout = LayoutSpec(
        backend=layout_backend,
        routing=routing_backend,
        node_size=default_node_size,
        padding=float(layout_data.get("padding", 1.2)),
        node_spacing=float(layout_data.get("node_spacing", 2.0)),
        layer_spacing=float(layout_data.get("layer_spacing", 3.0)),
        edge_spacing=float(layout_data.get("edge_spacing", 0.55)),
        edge_node_spacing=float(layout_data.get("edge_node_spacing", 0.8)),
        direction=str(layout_data.get("direction", "DOWN")).upper(),
        edge_routing=str(layout_data.get("edge_routing", "SPLINES")).upper(),
        spline_mode=str(layout_data.get("spline_mode", "CONSERVATIVE_SOFT")).upper(),
        label_placement=str(layout_data.get("label_placement", "elk")).lower(),
        units_per_cm=float(layout_data.get("units_per_cm", 72 / 2.54)),
        label_char_width=float(layout_data.get("label_char_width", 0.14)),
        label_line_height=float(layout_data.get("label_line_height", 0.42)),
        label_padding=_pair(
            layout_data.get("label_padding", [0.3, 0.18]),
            "layout.label_padding",
        ),
        elk_options=_options(layout_data.get("elk_options"), "layout.elk_options"),
    )
    if layout.units_per_cm <= 0:
        raise ValueError("layout.units_per_cm must be positive")
    if layout.label_placement not in {"elk", "overlay"}:
        raise ValueError("layout.label_placement must be 'elk' or 'overlay'")

    nodes: list[NodeSpec] = []
    identifiers: set[str] = set()
    for index, raw_node in enumerate(data.get("nodes", ())):
        identifier = str(raw_node["id"])
        if identifier in identifiers:
            raise ValueError(f"duplicate node id: {identifier}")
        identifiers.add(identifier)
        position = (
            _pair(raw_node["position"], f"nodes[{index}].position")
            if "position" in raw_node
            else None
        )
        if layout_backend == "manual" and position is None:
            raise ValueError(f"nodes[{index}].position is required for manual layout")
        size = (
            _pair(raw_node["size"], f"nodes[{index}].size")
            if "size" in raw_node
            else default_node_size
        )
        if min(size) <= 0:
            raise ValueError(f"nodes[{index}].size values must be positive")
        nodes.append(
            NodeSpec(
                identifier=identifier,
                position=position,
                size=size,
                title=str(raw_node["title"]),
                statement=str(raw_node["statement"]),
                options=str(raw_node.get("options", "")),
                layout_options=_options(
                    raw_node.get("layout_options"),
                    f"nodes[{index}].layout_options",
                ),
            )
        )
    if not nodes:
        raise ValueError("a graph must contain at least one node")

    edges: list[EdgeSpec] = []
    for index, raw_edge in enumerate(data.get("edges", ())):
        source = str(raw_edge["source"])
        target = str(raw_edge["target"])
        if source not in identifiers or target not in identifiers:
            raise ValueError(
                f"edges[{index}] references unknown nodes: {source} -> {target}"
            )
        edge_variants = frozenset(
            str(value) for value in raw_edge.get("variants", variants)
        )
        unknown_variants = edge_variants.difference(variants)
        if unknown_variants:
            names = ", ".join(sorted(unknown_variants))
            raise ValueError(f"edges[{index}] uses unknown variants: {names}")
        controls = tuple(
            _pair(control, f"edges[{index}].controls")
            for control in raw_edge.get("controls", ())
        )
        if len(controls) not in (0, 2):
            raise ValueError(f"edges[{index}].controls must contain zero or two points")
        edges.append(
            EdgeSpec(
                source=source,
                target=target,
                label=str(raw_edge.get("label", "")),
                variants=edge_variants,
                start_offset=_pair(
                    raw_edge.get("start_offset", [0, 0]),
                    f"edges[{index}].start_offset",
                ),
                end_offset=_pair(
                    raw_edge.get("end_offset", [0, 0]),
                    f"edges[{index}].end_offset",
                ),
                controls=controls,
                options=str(raw_edge.get("options", "")),
                label_options=str(raw_edge.get("label_options", "")),
                layout_options=_options(
                    raw_edge.get("layout_options"),
                    f"edges[{index}].layout_options",
                ),
            )
        )

    return GraphSpec(
        name=str(graph.get("name", path.stem)),
        title=str(graph.get("title", path.stem)),
        variants=variants,
        bounds=bounds,
        tikz_options=str(graph.get("tikz_options", "")),
        node_options=str(styles.get("node", "")),
        edge_options=str(styles.get("edge", "")),
        label_options=str(styles.get("label", "")),
        layout=layout,
        nodes=tuple(nodes),
        edges=tuple(edges),
    )
