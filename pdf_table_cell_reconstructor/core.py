"""Core 2D bounding-box clustering, span resolution, and Markdown/CSV table reconstruction."""
import csv
import io
import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple


class TableGeometryError(ValueError):
    """Raised on invalid bounding boxes, negative tolerances, or malformed table params."""


@dataclass(frozen=True)
class PdfCellBox:
    """Extracted PDF cell bounding box and text."""
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    def __post_init__(self) -> None:
        for val in (self.x0, self.y0, self.x1, self.y1):
            if not math.isfinite(val):
                raise TableGeometryError("Bounding box coordinates must be finite")
        if self.x0 > self.x1 or self.y0 > self.y1:
            raise TableGeometryError(
                f"Invalid bbox ({self.x0}, {self.y0}, {self.x1}, {self.y1}): requires x0<=x1 and y0<=y1"
            )


@dataclass(frozen=True)
class SpanCell:
    """Cell positioned in the reconstructed logical grid with row/col span."""
    row: int
    col: int
    rowspan: int
    colspan: int
    text: str
    is_header: bool


@dataclass(frozen=True)
class ReconstructedTable:
    """Reconstructed logical table grid with Markdown and CSV serialization."""
    num_rows: int
    num_cols: int
    header_rows: int
    grid: Tuple[Tuple[str, ...], ...]
    cells: Tuple[SpanCell, ...]

    def to_markdown(self) -> str:
        """Render as a GitHub-Flavored Markdown table."""
        if self.num_rows == 0 or self.num_cols == 0:
            return ""

        def esc(s: str) -> str:
            return " ".join(s.split()).replace("|", "\\|")

        lines: List[str] = []
        if self.header_rows > 1:
            # Collapse multi-row header bands into single GFM header row with " / " join
            merged_headers: List[str] = []
            for c in range(self.num_cols):
                parts = [esc(self.grid[r][c]) for r in range(min(self.header_rows, self.num_rows)) if esc(self.grid[r][c])]
                # Deduplicate consecutive identical parts from colspan propagation
                dedup: List[str] = []
                for p in parts:
                    if not dedup or dedup[-1] != p:
                        dedup.append(p)
                merged_headers.append(" / ".join(dedup))
            lines.append("| " + " | ".join(merged_headers) + " |")
            lines.append("| " + " | ".join(["---"] * self.num_cols) + " |")
            body_start = min(self.header_rows, self.num_rows)
        else:
            head = [esc(v) for v in self.grid[0]]
            lines.append("| " + " | ".join(head) + " |")
            lines.append("| " + " | ".join(["---"] * self.num_cols) + " |")
            body_start = 1

        for r in range(body_start, self.num_rows):
            row_vals = [esc(v) for v in self.grid[r]]
            lines.append("| " + " | ".join(row_vals) + " |")
        return "\n".join(lines)

    def to_csv(self) -> str:
        """Render as RFC-4180 CSV text."""
        if self.num_rows == 0 or self.num_cols == 0:
            return ""
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        for row in self.grid:
            writer.writerow([" ".join(cell.split()) for cell in row])
        return buf.getvalue()


def _cluster_intervals(intervals: List[Tuple[float, float]], tol: float) -> List[Tuple[float, float]]:
    """Cluster 1D coordinate intervals into ordered row/column bands."""
    if not intervals:
        return []
    # Sort by start, narrower spans first so merged cells do not collapse distinct sub-columns
    ordered = sorted(intervals, key=lambda iv: (iv[0], iv[1] - iv[0]))
    bands: List[Tuple[float, float]] = []

    # First pass: determine atomic column/row anchors using non-spanning intervals when possible
    min_width = min((iv[1] - iv[0]) for iv in ordered)
    for start, end in ordered:
        width = end - start
        # Wide spanning boxes are mapped onto bands after elementary bands are formed
        if bands and width > max(min_width * 1.8 + tol, tol * 2.0):
            continue
        placed = False
        for idx, (b0, b1) in enumerate(bands):
            if abs(start - b0) <= tol or (start < b1 - tol and end > b0 + tol and width <= (b1 - b0) * 1.4 + tol):
                bands[idx] = (min(b0, start), max(b1, end))
                placed = True
                break
        if not placed:
            bands.append((start, end))

    if not bands:
        bands = [ordered[0]]
    bands.sort(key=lambda b: b[0])
    return bands


def _overlapping_band_indices(start: float, end: float, bands: List[Tuple[float, float]], tol: float) -> List[int]:
    hits: List[int] = []
    for idx, (b0, b1) in enumerate(bands):
        overlap = min(end, b1) - max(start, b0)
        band_w = max(1e-6, b1 - b0)
        if overlap > max(0.0, min(tol, band_w * 0.25)) or (abs(start - b0) <= tol and abs(end - b1) <= tol):
            hits.append(idx)
    if not hits:
        # Fallback to nearest band center
        mid = 0.5 * (start + end)
        nearest = min(range(len(bands)), key=lambda i: abs(0.5 * (bands[i][0] + bands[i][1]) - mid))
        hits.append(nearest)
    return list(range(hits[0], hits[-1] + 1))


class TableReconstructor:
    """Reconstructs logical grid, spans, and headers from PDF bounding boxes."""

    def __init__(
        self,
        row_tol: float = 3.0,
        col_tol: float = 3.0,
        y_origin: str = "top",
        header_rows: int = 1,
        repeat_merged_text: bool = True,
    ) -> None:
        if row_tol < 0.0 or col_tol < 0.0:
            raise TableGeometryError("row_tol and col_tol must be >= 0")
        if y_origin not in ("top", "bottom"):
            raise TableGeometryError("y_origin must be 'top' or 'bottom'")
        if header_rows < 0:
            raise TableGeometryError("header_rows must be >= 0")
        self.row_tol = row_tol
        self.col_tol = col_tol
        self.y_origin = y_origin
        self.header_rows = header_rows
        self.repeat_merged_text = repeat_merged_text

    def reconstruct(self, boxes: Sequence[PdfCellBox]) -> ReconstructedTable:
        """Reconstruct a table from raw PDF cell bounding boxes."""
        if not boxes:
            return ReconstructedTable(0, 0, self.header_rows, (), ())

        normed: List[PdfCellBox] = []
        for b in boxes:
            if self.y_origin == "bottom":
                normed.append(PdfCellBox(b.x0, -b.y1, b.x1, -b.y0, b.text))
            else:
                normed.append(b)

        row_bands = _cluster_intervals([(b.y0, b.y1) for b in normed], self.row_tol)
        col_bands = _cluster_intervals([(b.x0, b.x1) for b in normed], self.col_tol)

        n_rows = len(row_bands)
        n_cols = len(col_bands)
        grid: List[List[str]] = [["" for _ in range(n_cols)] for _ in range(n_rows)]
        span_cells: List[SpanCell] = []

        for b in sorted(normed, key=lambda item: (item.y0, item.x0)):
            r_idxs = _overlapping_band_indices(b.y0, b.y1, row_bands, self.row_tol)
            c_idxs = _overlapping_band_indices(b.x0, b.x1, col_bands, self.col_tol)
            r0, c0 = r_idxs[0], c_idxs[0]
            rspan, cspan = len(r_idxs), len(c_idxs)
            clean_text = " ".join(b.text.split())
            is_header = r0 < self.header_rows

            span_cells.append(
                SpanCell(
                    row=r0,
                    col=c0,
                    rowspan=rspan,
                    colspan=cspan,
                    text=clean_text,
                    is_header=is_header,
                )
            )
            for rr in r_idxs:
                for cc in c_idxs:
                    if rr == r0 and cc == c0:
                        grid[rr][cc] = (grid[rr][cc] + " " + clean_text).strip()
                    elif self.repeat_merged_text and not grid[rr][cc]:
                        grid[rr][cc] = clean_text

        return ReconstructedTable(
            num_rows=n_rows,
            num_cols=n_cols,
            header_rows=self.header_rows,
            grid=tuple(tuple(row) for row in grid),
            cells=tuple(span_cells),
        )
