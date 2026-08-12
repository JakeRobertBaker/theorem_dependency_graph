"""Input formats and validated theorem dependency graph models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import tomllib
from typing import Any

import yaml


Point = tuple[float, float]
OptionValue = str | bool | int | float
LayoutOptions = dict[str, OptionValue]

MARKDOWN_SCHEMA = "theorem-dependency-graph/v1"
_FRONT_MATTER_DELIMITER = re.compile(r"^---\s*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_H1 = re.compile(r"^ {0,3}#(?!#)(?:\s|$)")
_NODE_HEADING = re.compile(
    r"^ {0,3}#(?!#)\s+(.+?)\s+\{#([A-Za-z0-9][A-Za-z0-9_.:-]*)\}\s*$"
)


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
        raise ValueError(f"{context} must be a mapping")
    options: LayoutOptions = {}
    for key, option in value.items():
        if not isinstance(option, (str, bool, int, float)):
            raise ValueError(f"{context}.{key} must be a scalar value")
        options[str(key)] = option
    return options


def _load_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as file:
        return tomllib.load(file)


def _mapping(value: Any, context: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be a mapping")
    return value


def _front_matter(text: str, path: Path) -> tuple[dict[str, Any], list[str]]:
    lines = text.splitlines()
    if not lines or not _FRONT_MATTER_DELIMITER.fullmatch(lines[0]):
        raise ValueError(f"{path.name} must begin with YAML front matter (`---`)")
    closing = next(
        (
            index
            for index, line in enumerate(lines[1:], start=1)
            if _FRONT_MATTER_DELIMITER.fullmatch(line)
        ),
        None,
    )
    if closing is None:
        raise ValueError(f"{path.name} has unclosed YAML front matter")
    try:
        data = yaml.safe_load("\n".join(lines[1:closing])) or {}
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML front matter in {path.name}: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"YAML front matter in {path.name} must be a mapping")
    return data, lines[closing + 1 :]


def _markdown_sections(lines: list[str], path: Path) -> list[tuple[str, str, str]]:
    headings: list[tuple[int, str, str]] = []
    fence: tuple[str, int] | None = None
    for index, line in enumerate(lines):
        fence_match = _FENCE.match(line) if fence is None else None
        if fence_match is not None:
            marker = fence_match.group(1)
            fence = marker[0], len(marker)
            continue
        if fence is not None:
            closing = rf"^ {{0,3}}{re.escape(fence[0])}{{{fence[1]},}}[ \t]*$"
            if re.fullmatch(closing, line):
                fence = None
            continue
        heading = _NODE_HEADING.fullmatch(line)
        if heading:
            headings.append((index, heading.group(2), heading.group(1).strip()))
        elif _H1.match(line):
            raise ValueError(
                f"{path.name}:{index + 1}: level-one headings must use "
                "`# Theorem name {#stable-id}`"
            )

    if not headings:
        raise ValueError(f"{path.name} must contain at least one theorem heading")
    if any(line.strip() for line in lines[: headings[0][0]]):
        raise ValueError(
            f"{path.name} contains content before its first theorem heading"
        )

    sections: list[tuple[str, str, str]] = []
    identifiers: set[str] = set()
    for position, (line_index, identifier, title) in enumerate(headings):
        if identifier in identifiers:
            raise ValueError(f"duplicate node id: {identifier}")
        identifiers.add(identifier)
        end = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        statement = "\n".join(lines[line_index + 1 : end]).strip()
        if not statement:
            raise ValueError(f"node {identifier!r} must have a theorem statement")
        paragraphs = re.split(r"\n\s*\n", statement)
        statement = "\n\n".join(
            re.sub(r"\s*\n\s*", " ", paragraph) for paragraph in paragraphs
        )
        sections.append((identifier, title, statement))
    return sections


def _load_markdown(path: Path) -> dict[str, Any]:
    data, body = _front_matter(path.read_text(encoding="utf-8"), path)
    schema = data.pop("schema", None)
    if schema != MARKDOWN_SCHEMA:
        raise ValueError(
            f"{path.name} must declare `schema: {MARKDOWN_SCHEMA}`"
        )

    raw_node_metadata = data.get("nodes", {}) or {}
    if not isinstance(raw_node_metadata, dict):
        raise ValueError("nodes must be a mapping keyed by heading ID")
    sections = _markdown_sections(body, path)
    section_ids = {identifier for identifier, _, _ in sections}
    unknown_metadata = set(str(key) for key in raw_node_metadata).difference(
        section_ids
    )
    if unknown_metadata:
        names = ", ".join(sorted(unknown_metadata))
        raise ValueError(f"node metadata has no matching heading: {names}")

    nodes: list[dict[str, Any]] = []
    for identifier, title, statement in sections:
        metadata = raw_node_metadata.get(identifier, {}) or {}
        if not isinstance(metadata, dict):
            raise ValueError(f"nodes.{identifier} must be a mapping")
        metadata = dict(metadata)
        reserved = {"id", "title", "statement"}.intersection(metadata)
        if reserved:
            names = ", ".join(sorted(reserved))
            raise ValueError(f"nodes.{identifier} cannot override: {names}")
        partition = metadata.pop("partition", None)
        if partition is not None:
            if not isinstance(partition, int) or isinstance(partition, bool):
                raise ValueError(f"nodes.{identifier}.partition must be an integer")
            layout_options = dict(
                _mapping(
                    metadata.get("layout_options"),
                    f"nodes.{identifier}.layout_options",
                )
            )
            partition_key = "elk.partitioning.partition"
            if partition_key in layout_options:
                raise ValueError(
                    f"nodes.{identifier} sets both partition and {partition_key}"
                )
            layout_options[partition_key] = partition
            metadata["layout_options"] = layout_options
        nodes.append(
            {
                "id": identifier,
                "title": title,
                "statement": statement,
                **metadata,
            }
        )
    data["nodes"] = nodes
    return data


def _edge_label(value: Any, context: str) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        if not all(isinstance(line, str) for line in value):
            raise ValueError(f"{context} list entries must be strings")
        return r"\\".join(line.strip() for line in value)
    if not isinstance(value, str):
        raise ValueError(f"{context} must be a string or list of strings")
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    return r"\\".join(lines)


def _spec_from_data(data: dict[str, Any], path: Path) -> GraphSpec:
    """Validate a format-neutral mapping and build the canonical graph model."""

    graph = _mapping(data.get("graph"), "graph")
    styles = _mapping(data.get("styles"), "styles")
    layout_data = _mapping(data.get("layout"), "layout")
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
    raw_nodes = data.get("nodes", ())
    if not isinstance(raw_nodes, (list, tuple)):
        raise ValueError("nodes must be a list")
    for index, raw_node in enumerate(raw_nodes):
        if not isinstance(raw_node, dict):
            raise ValueError(f"nodes[{index}] must be a mapping")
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
    raw_edges = data.get("edges", ())
    if not isinstance(raw_edges, (list, tuple)):
        raise ValueError("edges must be a list")
    for index, raw_edge in enumerate(raw_edges):
        if not isinstance(raw_edge, dict):
            raise ValueError(f"edges[{index}] must be a mapping")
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
                label=_edge_label(
                    raw_edge.get("label", ""), f"edges[{index}].label"
                ),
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


def load_spec(path: Path) -> GraphSpec:
    """Load and validate a TOML or Markdown/YAML graph specification."""
    suffix = path.suffix.lower()
    if suffix == ".toml":
        data = _load_toml(path)
    elif suffix in {".md", ".markdown"}:
        data = _load_markdown(path)
    else:
        raise ValueError(
            f"unsupported graph format {path.suffix!r}; use .toml, .md, or .markdown"
        )
    return _spec_from_data(data, path)
