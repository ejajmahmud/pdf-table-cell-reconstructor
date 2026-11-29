import contextlib
import io
import json
import unittest
from pdf_table_cell_reconstructor import (
    PdfCellBox,
    TableGeometryError,
    TableReconstructor,
)
from pdf_table_cell_reconstructor.cli import main


class TestPdfTableCellReconstructor(unittest.TestCase):
    def test_merged_header_colspan_and_markdown(self):
        cells = [
            PdfCellBox(0, 0, 200, 20, "Region Sales"),
            PdfCellBox(0, 24, 98, 44, "East"),
            PdfCellBox(102, 24, 200, 44, "West"),
            PdfCellBox(0, 48, 98, 68, "100"),
            PdfCellBox(102, 48, 200, 68, "200"),
        ]
        table = TableReconstructor(header_rows=2).reconstruct(cells)
        self.assertEqual(table.num_rows, 3)
        self.assertEqual(table.num_cols, 2)
        self.assertEqual(table.cells[0].colspan, 2)
        md = table.to_markdown()
        self.assertIn("| Region Sales / East | Region Sales / West |", md)
        self.assertIn("| 100 | 200 |", md)

    def test_bottom_up_pdf_y_origin_and_csv_escaping(self):
        # In PDF bottom-up coords, higher y0/y1 is higher on the page
        cells = [
            PdfCellBox(0, 100, 80, 120, "Item"),
            PdfCellBox(90, 100, 180, 120, "Notes"),
            PdfCellBox(0, 70, 80, 90, "A|B"),
            PdfCellBox(90, 70, 180, 90, "alpha, beta"),
        ]
        table = TableReconstructor(y_origin="bottom", header_rows=1).reconstruct(cells)
        self.assertEqual(table.grid[0], ("Item", "Notes"))
        self.assertEqual(table.grid[1], ("A|B", "alpha, beta"))
        self.assertIn("A\\|B", table.to_markdown())
        self.assertIn('"alpha, beta"', table.to_csv())

    def test_rowspan_detection_and_baseline_jitter(self):
        cells = [
            PdfCellBox(0, 0, 80, 44, "Group X"),
            PdfCellBox(85, 0, 160, 20, "Metric 1"),
            PdfCellBox(85, 24, 160, 44, "Metric 2"),
        ]
        table = TableReconstructor(header_rows=0, repeat_merged_text=False).reconstruct(cells)
        self.assertEqual(table.cells[0].rowspan, 2)
        self.assertEqual(table.grid[1][0], "")

    def test_empty_and_invalid_geometry_errors(self):
        empty = TableReconstructor().reconstruct([])
        self.assertEqual(empty.num_rows, 0)
        self.assertEqual(empty.to_markdown(), "")
        with self.assertRaises(TableGeometryError):
            PdfCellBox(100, 0, 50, 20, "bad x")
        with self.assertRaises(TableGeometryError):
            TableReconstructor(y_origin="middle")

    def test_cli_json_and_markdown(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["--format", "json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["num_rows"], 3)
        self.assertEqual(out["num_cols"], 3)


if __name__ == "__main__":
    unittest.main()
