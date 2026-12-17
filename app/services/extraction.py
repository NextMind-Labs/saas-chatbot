"""Text extraction from PDF / DOCX / TXT. Heavy libraries are imported lazily."""
import codecs
import logging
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


def _extract_pdf(path: Path) -> list[PageText]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise ExtractionError("PDF is password protected")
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


def extract_text(path: Path, extension: str) -> list[PageText]:
    extension = extension.lower().lstrip(".")
    if extension == "txt":
        pages = _extract_txt(path)
    elif extension == "pdf":
        pages = _extract_pdf(path)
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
