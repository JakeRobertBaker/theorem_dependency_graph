"""Build fixed-layout, variant-aware theorem graphs with tikz-python."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
from typing import Any

from tikzpy import TikzPicture


@dataclass(frozen=True)
class NodeSpec:
    identifier: str
    position: tuple[float, float]
    title: str
    statement: str
    options: str = ""


@dataclass(frozen=True)
class EdgeSpec:
    source: str
    target: str
    label: str
    variants: frozenset[str]
    start_offset: tuple[float, float] = (0.0, 0.0)
    end_offset: tuple[float, float] = (0.0, 0.0)
    controls: tuple[tuple[float, float], ...] = ()
    options: str = ""
    label_options: str = ""


@dataclass(frozen=True)
class GraphSpec:
    name: str
    title: str
    variants: tuple[str, ...]
    bounds: tuple[float, float, float, float]
    tikz_options: str
    node_options: str
    edge_options: str
    label_options: str
    nodes: tuple[NodeSpec, ...]
    edges: tuple[EdgeSpec, ...]


DOCUMENT_TEMPLATE = r"""\documentclass[tikz,border=2pt]{standalone}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{amsmath,amssymb}
\usepackage[dvipsnames]{xcolor}
\usetikzlibrary{arrows.meta}
\begin{document}
% Generated from __SOURCE_NAME__ by theorem-dependency-graph.
__TIKZ_CODE__\end{document}
"""


def _pair(value: Any, context: str) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{context} must contain exactly two numbers")
    return float(value[0]), float(value[1])


def _join_options(*values: str) -> str:
    return ", ".join(value.strip(" ,") for value in values if value.strip(" ,"))


def load_spec(path: Path) -> GraphSpec:
    """Load and validate a TOML graph specification."""
    with path.open("rb") as file:
        data = tomllib.load(file)

    graph = data.get("graph", {})
    styles = data.get("styles", {})
    variants = tuple(graph.get("variants", ()))
    if not variants or len(set(variants)) != len(variants):
        raise ValueError("graph.variants must contain unique variant names")

    raw_bounds = graph.get("bounds")
    if not isinstance(raw_bounds, list) or len(raw_bounds) != 4:
        raise ValueError("graph.bounds must be [x_min, y_min, x_max, y_max]")
    bounds = tuple(float(value) for value in raw_bounds)
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        raise ValueError("graph.bounds minima must be smaller than maxima")

    nodes: list[NodeSpec] = []
    identifiers: set[str] = set()
    for index, raw_node in enumerate(data.get("nodes", ())):
        identifier = str(raw_node["id"])
        if identifier in identifiers:
            raise ValueError(f"duplicate node id: {identifier}")
        identifiers.add(identifier)
        nodes.append(
            NodeSpec(
                identifier=identifier,
                position=_pair(raw_node["position"], f"nodes[{index}].position"),
                title=str(raw_node["title"]),
                statement=str(raw_node["statement"]),
                options=str(raw_node.get("options", "")),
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
        edge_variants = frozenset(raw_edge.get("variants", variants))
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
            )
        )

    return GraphSpec(
        name=str(graph.get("name", path.stem)),
        title=str(graph.get("title", path.stem)),
        variants=variants,
        bounds=bounds,  # type: ignore[arg-type]
        tikz_options=str(graph.get("tikz_options", "")),
        node_options=str(styles.get("node", "")),
        edge_options=str(styles.get("edge", "")),
        label_options=str(styles.get("label", "")),
        nodes=tuple(nodes),
        edges=tuple(edges),
    )


def build_picture(spec: GraphSpec, variant: str) -> TikzPicture:
    """Create a TikzPicture while keeping layout independent of edge variants."""
    if variant not in spec.variants:
        raise ValueError(f"unknown variant {variant!r}; choose from {spec.variants}")

    picture = TikzPicture(options=spec.tikz_options)
    x_min, y_min, x_max, y_max = spec.bounds
    picture.add_command(
        rf"\path[use as bounding box] ({x_min},{y_min}) rectangle ({x_max},{y_max});"
    )
    positions = {node.identifier: node.position for node in spec.nodes}

    # Draw arrows first so theorem boxes cleanly mask any line beneath them.
    for edge in spec.edges:
        if variant not in edge.variants:
            continue
        source = positions[edge.source]
        target = positions[edge.target]
        start = (
            source[0] + edge.start_offset[0],
            source[1] + edge.start_offset[1],
        )
        end = (
            target[0] + edge.end_offset[0],
            target[1] + edge.end_offset[1],
        )
        line = picture.line(
            start,
            end,
            options=_join_options(spec.edge_options, edge.options),
            control_pts=list(edge.controls),
        )
        if edge.label:
            line.add_node(
                options=_join_options(spec.label_options, edge.label_options),
                text=edge.label,
            )

    for node in spec.nodes:
        content = rf"\textbf{{{node.title}}}\par\medskip {node.statement}"
        picture.node(
            node.position,
            options=_join_options(spec.node_options, node.options),
            text=content,
        )
    return picture


def _require_command(command: str) -> str:
    resolved = shutil.which(command)
    if resolved is None:
        raise RuntimeError(
            f"required command {command!r} was not found; see README.md for TeX setup"
        )
    return resolved


def _run(command: list[str], *, cwd: Path) -> None:
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    if result.returncode != 0:
        output = "\n".join(part for part in (result.stdout, result.stderr) if part)
        raise RuntimeError(f"command failed: {' '.join(command)}\n{output}")


def render_graph(
    spec_path: Path,
    output_dir: Path,
    variants: tuple[str, ...] | None = None,
    *,
    tex_only: bool = False,
    keep_pdf: bool = False,
) -> list[Path]:
    """Render selected variants to standalone TeX and, by default, SVG."""
    spec_path = spec_path.resolve()
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    spec = load_spec(spec_path)
    selected = variants or spec.variants
    unknown = set(selected).difference(spec.variants)
    if unknown:
        raise ValueError(f"unknown variants: {', '.join(sorted(unknown))}")

    latexmk = _require_command("latexmk") if not tex_only else ""
    dvisvgm = _require_command("dvisvgm") if not tex_only else ""
    outputs: list[Path] = []
    for variant in selected:
        picture = build_picture(spec, variant)
        stem = f"{spec.name}-{variant}"
        tex_path = output_dir / f"{stem}.tex"
        document = DOCUMENT_TEMPLATE.replace("__SOURCE_NAME__", spec_path.name).replace(
            "__TIKZ_CODE__", picture.code()
        )
        tex_path.write_text(document, encoding="utf-8")
        outputs.append(tex_path)
        if tex_only:
            continue

        with tempfile.TemporaryDirectory(prefix="theorem-graph-") as temp_name:
            temp_dir = Path(temp_name)
            temp_tex = temp_dir / tex_path.name
            shutil.copy2(tex_path, temp_tex)
            _run(
                [
                    latexmk,
                    "-dvi",
                    "-halt-on-error",
                    "-interaction=nonstopmode",
                    temp_tex.name,
                ],
                cwd=temp_dir,
            )
            dvi_path = temp_tex.with_suffix(".dvi")
            svg_path = output_dir / f"{stem}.svg"
            _run(
                [
                    dvisvgm,
                    "--page=1",
                    "--bbox=papersize",
                    "--exact",
                    "--no-fonts",
                    f"--output={svg_path}",
                    str(dvi_path),
                ],
                cwd=temp_dir,
            )
            outputs.append(svg_path)
            if keep_pdf:
                _run(
                    [
                        latexmk,
                        "-pdf",
                        "-halt-on-error",
                        "-interaction=nonstopmode",
                        temp_tex.name,
                    ],
                    cwd=temp_dir,
                )
                pdf_path = temp_tex.with_suffix(".pdf")
                published_pdf = output_dir / f"{stem}.pdf"
                shutil.copy2(pdf_path, published_pdf)
                outputs.append(published_pdf)
    return outputs
