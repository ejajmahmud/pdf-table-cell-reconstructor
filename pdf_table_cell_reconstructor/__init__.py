"""PDF Table Cell Reconstructor: recover spans, headers, Markdown, and CSV from bboxes."""
from .core import (
    PdfCellBox,
    ReconstructedTable,
    SpanCell,
    TableGeometryError,
    TableReconstructor,
)

__version__ = "0.1.0"
__all__ = [
    "PdfCellBox",
    "ReconstructedTable",
    "SpanCell",
    "TableGeometryError",
    "TableReconstructor",
    "__version__",
]
