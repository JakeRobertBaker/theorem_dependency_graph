"""Build backend-neutral, variant-aware theorem graphs with tikz-python."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from tikzpy import TikzPicture

from theorem_dependency_graph.layout import EdgeGeometry, GraphGeometry, compute_layout
from theorem_dependency_graph.model import EdgeSpec, GraphSpec, NodeSpec, load_spec


TEX_PACKAGES = r"""\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{amsmath,amssymb}
\usepackage[dvipsnames]{xcolor}
\usetikzlibrary{arrows.meta}
% Compact first-level lists inside theorem boxes without requiring enumitem.
\setlength{\leftmargini}{1.35em}
\makeatletter
\def\@listi{\leftmargin\leftmargini
  \topsep 2pt plus 1pt minus 1pt
  \parsep 0pt
  \itemsep 1pt plus .5pt
  \partopsep 0pt}
\makeatother
"""


DOCUMENT_TEMPLATE = r"""\documentclass[tikz,border=2pt]{standalone}
__TEX_PACKAGES__
\begin{document}
% Generated from __SOURCE_NAME__ by theorem-dependency-graph.
__TIKZ_CODE__\end{document}
"""


MEASUREMENT_TEMPLATE = r"""\documentclass{article}
\usepackage{tikz}
__TEX_PACKAGES__
\pagestyle{empty}
\newsavebox{\tdgmeasurebox}
\begin{document}
__MEASUREMENTS__
\null
\end{document}
"""


_MEASUREMENT = re.compile(
    r"TDG-NODE-(?P<index>\d+)-(?P<dimension>WIDTH|HEIGHT)=(?P<value>[0-9.]+)pt"
)
_TEX_POINTS_PER_CM = 72.27 / 2.54


def _node_content(node: NodeSpec) -> str:
    return rf"\textbf{{{node.title}}}\par\medskip {node.statement}"


def _measurement_document(spec: GraphSpec) -> str:
    commands = []
    for index, node in enumerate(spec.nodes):
        commands.append(
            rf"""\setbox\tdgmeasurebox=\hbox{{%
\begin{{tikzpicture}}[{spec.tikz_options}]
\node[{_join_options(spec.node_options, node.options)}] at (0,0)
  {{{_node_content(node)}}};
\end{{tikzpicture}}}}
\typeout{{TDG-NODE-{index}-WIDTH=\the\wd\tdgmeasurebox}}
\typeout{{TDG-NODE-{index}-HEIGHT=\the\dimexpr\ht\tdgmeasurebox+\dp\tdgmeasurebox\relax}}"""
        )
    return (
        MEASUREMENT_TEMPLATE.replace("__TEX_PACKAGES__", TEX_PACKAGES)
        .replace("__MEASUREMENTS__", "\n".join(commands))
    )


def _measure_nodes(spec: GraphSpec, latexmk: str) -> GraphSpec:
    """Typeset nodes once and enlarge ELK boxes to their true TikZ dimensions."""
    with tempfile.TemporaryDirectory(prefix="theorem-graph-measure-") as temp_name:
        temp_dir = Path(temp_name)
        source = temp_dir / "measure.tex"
        source.write_text(_measurement_document(spec), encoding="utf-8")
        _run(
            [
                latexmk,
                "-dvi",
                "-halt-on-error",
                "-interaction=nonstopmode",
                source.name,
            ],
            cwd=temp_dir,
        )
        log = source.with_suffix(".log").read_text(encoding="utf-8", errors="replace")

    measured: dict[int, dict[str, float]] = {}
    for match in _MEASUREMENT.finditer(log):
        measured.setdefault(int(match["index"]), {})[match["dimension"]] = (
            float(match["value"]) / _TEX_POINTS_PER_CM
        )
    if len(measured) != len(spec.nodes) or any(
        set(dimensions) != {"WIDTH", "HEIGHT"} for dimensions in measured.values()
    ):
        raise RuntimeError("LaTeX did not report dimensions for every theorem node")

    nodes = tuple(
        replace(
            node,
            size=(
                max(node.size[0], measured[index]["WIDTH"]),
                max(node.size[1], measured[index]["HEIGHT"]),
            ),
        )
        for index, node in enumerate(spec.nodes)
    )
    return replace(spec, nodes=nodes)


def _join_options(*values: str) -> str:
    return ", ".join(value.strip(" ,") for value in values if value.strip(" ,"))


def _point(point: tuple[float, float]) -> str:
    return f"({point[0]:.6f},{point[1]:.6f})"


def _elk_path(geometry: EdgeGeometry, options: str) -> str:
    if geometry.spline:
        segments = [_point(geometry.points[0])]
        for index in range(1, len(geometry.points), 3):
            segments.append(
                " .. controls "
                f"{_point(geometry.points[index])} and "
                f"{_point(geometry.points[index + 1])} .. "
                f"{_point(geometry.points[index + 2])}"
            )
        path = "".join(segments)
    else:
        path = " -- ".join(_point(point) for point in geometry.points)
    return rf"\draw[{options}] {path};"


def _absolute_label_options(options: str) -> str:
    """Remove path-relative placement keys from an absolute ELK label node."""
    relative = {"above", "below", "left", "right", "sloped", "allow upside down"}
    kept = []
    for option in options.split(","):
        stripped = option.strip()
        if not stripped or stripped in relative or stripped.startswith("pos="):
            continue
        kept.append(stripped)
    return ", ".join(kept)


def build_picture(
    spec: GraphSpec,
    variant: str,
    geometry: GraphGeometry | None = None,
) -> TikzPicture:
    """Create a TikzPicture from one shared full-graph layout."""
    if variant not in spec.variants:
        raise ValueError(f"unknown variant {variant!r}; choose from {spec.variants}")

    geometry = geometry or compute_layout(spec)
    picture = TikzPicture(options=spec.tikz_options)
    x_min, y_min, x_max, y_max = geometry.bounds
    picture.add_command(
        rf"\path[use as bounding box] ({x_min},{y_min}) rectangle ({x_max},{y_max});"
    )

    # Draw arrows first so theorem boxes cleanly mask any line beneath them.
    for edge, edge_geometry in zip(spec.edges, geometry.edges, strict=True):
        if variant not in edge.variants:
            continue
        edge_options = _join_options(spec.edge_options, edge.options)
        if spec.layout.routing == "manual":
            line = picture.line(
                edge_geometry.points[0],
                edge_geometry.points[-1],
                options=edge_options,
                control_pts=list(edge_geometry.points[1:-1]),
            )
            if edge.label:
                line.add_node(
                    options=_join_options(spec.label_options, edge.label_options),
                    text=edge.label,
                )
        else:
            picture.add_command(_elk_path(edge_geometry, edge_options))
            if edge.label and edge_geometry.label_center is not None:
                picture.node(
                    edge_geometry.label_center,
                    options=_absolute_label_options(
                        _join_options(spec.label_options, edge.label_options)
                    ),
                    text=edge.label,
                )

    for node in spec.nodes:
        picture.node(
            geometry.nodes[node.identifier].center,
            options=_join_options(spec.node_options, node.options),
            text=_node_content(node),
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

    # TeX knows the real height of paragraphs, lists, and display mathematics.
    # Keep --tex-only usable without TeX, but measure whenever it is available.
    latexmk = _require_command("latexmk") if not tex_only else shutil.which("latexmk")
    dvisvgm = _require_command("dvisvgm") if not tex_only else ""
    layout_spec = _measure_nodes(spec, latexmk) if latexmk else spec
    geometry = compute_layout(layout_spec)
    outputs: list[Path] = []
    for variant in selected:
        picture = build_picture(layout_spec, variant, geometry)
        stem = f"{spec.name}-{variant}"
        tex_path = output_dir / f"{stem}.tex"
        document = (
            DOCUMENT_TEMPLATE.replace("__TEX_PACKAGES__", TEX_PACKAGES)
            .replace("__SOURCE_NAME__", spec_path.name)
            .replace("__TIKZ_CODE__", picture.code())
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
