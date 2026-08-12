"""Command-line interface for theorem dependency graph rendering."""

from __future__ import annotations

import argparse
from pathlib import Path

from theorem_dependency_graph.renderer import render_graph


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Render a Markdown/YAML or TOML theorem graph with TikZ."
    )
    parser.add_argument(
        "spec", type=Path, help="path to a Markdown/YAML or TOML graph specification"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("build"),
        help="output directory (default: ./build)",
    )
    parser.add_argument(
        "--variant",
        action="append",
        dest="variants",
        help="variant to render; repeat as needed (default: all variants)",
    )
    parser.add_argument(
        "--tex-only",
        action="store_true",
        help="write standalone .tex files without compiling SVGs",
    )
    parser.add_argument(
        "--keep-pdf",
        action="store_true",
        help="also retain compiled PDF files",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    outputs = render_graph(
        args.spec,
        args.output_dir,
        tuple(args.variants) if args.variants else None,
        tex_only=args.tex_only,
        keep_pdf=args.keep_pdf,
    )
    for output in outputs:
        print(output.resolve())


if __name__ == "__main__":
    main()
