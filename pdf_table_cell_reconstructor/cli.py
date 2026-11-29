"""CLI for PDF Table Cell Reconstructor."""
import argparse
import json
import sys
from typing import Any, Dict, List, Optional
from .core import PdfCellBox, TableReconstructor


_DEMO_CELLS: List[Dict[str, Any]] = [
    {"x0": 0, "y0": 0, "x1": 200, "y1": 20, "text": "2026 Revenue"},
    {"x0": 205, "y0": 0, "x1": 300, "y1": 20, "text": "Margin"},
    {"x0": 0, "y0": 24, "x1": 95, "y1": 44, "text": "North"},
    {"x0": 100, "y0": 24, "x1": 200, "y1": 44, "text": "South"},
    {"x0": 205, "y0": 24, "x1": 300, "y1": 44, "text": "%"},
    {"x0": 0, "y0": 48, "x1": 95, "y1": 68, "text": "$120M"},
    {"x0": 100, "y0": 48, "x1": 200, "y1": 68, "text": "$85M"},
    {"x0": 205, "y0": 48, "x1": 300, "y1": 68, "text": "24.5%"},
]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Reconstruct Markdown/CSV tables from PDF bboxes")
    parser.add_argument("--input", help="Path to JSON array of {x0, y0, x1, y1, text}")
    parser.add_argument("--format", choices=["markdown", "csv", "json"], default="markdown")
    parser.add_argument("--y-origin", choices=["top", "bottom"], default="top")
    parser.add_argument("--header-rows", type=int, default=2)
    args = parser.parse_args(argv)

    if args.input:
        with open(args.input, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    else:
        raw = _DEMO_CELLS

    boxes = [
        PdfCellBox(float(c["x0"]), float(c["y0"]), float(c["x1"]), float(c["y1"]), str(c["text"]))
        for c in raw
    ]
    rec = TableReconstructor(y_origin=args.y_origin, header_rows=args.header_rows).reconstruct(boxes)

    if args.format == "markdown":
        print(rec.to_markdown())
    elif args.format == "csv":
        print(rec.to_csv(), end="")
    else:
        print(json.dumps({
            "num_rows": rec.num_rows,
            "num_cols": rec.num_cols,
            "grid": [list(r) for r in rec.grid],
            "spans": [
                {"row": c.row, "col": c.col, "rowspan": c.rowspan, "colspan": c.colspan, "text": c.text}
                for c in rec.cells
            ],
        }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
