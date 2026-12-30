"""Text extraction. Heavy libraries are imported lazily.

Run as a module it is the sandboxed child process used by the worker:
    python -m app.services.extraction <path> <extension> <max_pages> <max_rows>"""
import codecs
import csv
import io
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


class ExtractionError(Exception):
    pass


@dataclass
class PageText:
    page: int | None   # 1-based for PDF, None for DOCX/TXT
    text: str


def decode_text(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1256", "cp1252"):  # cp1256 = Windows Arabic
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _extract_txt(path: Path) -> list[PageText]:
    return [PageText(page=None, text=decode_text(path.read_bytes()))]


def _table_text(rows, max_rows: int, title: str = "") -> str:
    """One line per row as 'header: value', so every row still makes sense on its own."""
    lines: list[str] = []
    header: list[str] | None = None
    for row in rows:
        cells = ["" if c is None else str(c).strip() for c in row]
        if not any(cells):
            continue
        if header is None:
            header = cells
            continue
        if len(lines) >= max_rows:
            raise ExtractionError(f"The table has more than {max_rows} rows")
        pairs = [
            f"{header[i]}: {cell}" if i < len(header) and header[i] else cell
            for i, cell in enumerate(cells)
            if cell
        ]
        lines.append(" | ".join(pairs))
    if header and not lines:
        lines.append(" | ".join(c for c in header if c))
    if title and lines:
        lines.insert(0, title)
    return "\n\n".join(lines)


def _extract_csv(path: Path, max_rows: int) -> list[PageText]:
    text = decode_text(path.read_bytes())
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    try:
        return [PageText(None, _table_text(csv.reader(io.StringIO(text), dialect), max_rows))]
    except csv.Error as exc:
        raise ExtractionError("Could not read the CSV file") from exc


def _extract_xlsx(path: Path, max_rows: int) -> list[PageText]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(str(path), read_only=True, data_only=True)
        try:
            return [
                PageText(None, _table_text(ws.iter_rows(values_only=True), max_rows, ws.title))
                for ws in book.worksheets
            ]
        finally:
            book.close()
    except ExtractionError:
        raise
    except Exception as exc:
        log.warning("XLSX extraction failed for %s: %s", path.name, exc)
        raise ExtractionError("Could not read the XLSX file (it may be corrupted)") from exc


def _extract_pdf(path: Path, max_pages: int) -> list[PageText]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            try:
                opened = reader.decrypt("")
            except Exception:
                opened = 0
            if not opened:  # decrypt() reports a wrong password by returning 0
                raise ExtractionError("PDF is password protected")
        if len(reader.pages) > max_pages:
            raise ExtractionError(f"The PDF has more than {max_pages} pages")
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            pages.append(PageText(page=number, text=page.extract_text() or ""))
        return pages
    except ExtractionError:
        raise
    except Exception as exc:
        log.warning("PDF extraction failed for %s: %s", path.name, exc)
        raise ExtractionError("Could not read the PDF file (it may be corrupted)") from exc


def _extract_docx(path: Path) -> list[PageText]:
    from docx import Document as DocxDocument
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = DocxDocument(str(path))
        lines: list[str] = []
        for child in doc.element.body.iterchildren():
            if child.tag.endswith("}p"):
                text = Paragraph(child, doc).text.strip()
                if text:
                    lines.append(text)
            elif child.tag.endswith("}tbl"):
                for row in Table(child, doc).rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))
        return [PageText(page=None, text="\n\n".join(lines))]
    except Exception as exc:
        log.warning("DOCX extraction failed for %s: %s", path.name, exc)
        raise ExtractionError("Could not read the DOCX file (it may be corrupted)") from exc


def extract_text(
    path: Path, extension: str, max_pages: int = 1000, max_rows: int = 20000
) -> list[PageText]:
    extension = extension.lower().lstrip(".")
    if extension in ("txt", "md"):
        pages = _extract_txt(path)
    elif extension == "pdf":
        pages = _extract_pdf(path, max_pages)
    elif extension == "csv":
        pages = _extract_csv(path, max_rows)
    elif extension == "xlsx":
        pages = _extract_xlsx(path, max_rows)
    elif extension == "docx":
        pages = _extract_docx(path)
    else:
        raise ExtractionError(f"Unsupported file type: {extension}")

    if not any(p.text.strip() for p in pages):
        raise ExtractionError(
            "No extractable text found (scanned/image-only files need OCR, "
            "which is not supported yet)"
        )
    return pages


def _main(argv: list[str]) -> None:
    try:
        pages = extract_text(Path(argv[0]), argv[1], int(argv[2]), int(argv[3]))
        result = {"pages": [(p.page, p.text) for p in pages]}
    except ExtractionError as exc:
        result = {"error": str(exc)}
    sys.stdout.write(json.dumps(result))  # ASCII-only, safe on any console encoding


if __name__ == "__main__":
    _main(sys.argv[1:])
