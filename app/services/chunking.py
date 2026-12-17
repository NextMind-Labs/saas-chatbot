"""Text chunking. Pure Python: no app/config imports."""
import re
from dataclasses import dataclass

from app.services.extraction import PageText

MIN_CHUNK_CHARS = 20

# From the largest natural boundary to the smallest.
_SEPARATORS = ["\n\n", "\n", ". ", "؟ ", "? ", "! ", "؛ ", "; ", "، ", ", ", " "]


@dataclass
class Chunk:
    index: int
    text: str
    page: int | None


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _units(text: str, size: int, level: int = 0) -> list[str]:
    """Split text into pieces that are each <= size, preferring natural boundaries."""
    if len(text) <= size:
        return [text]
    if level >= len(_SEPARATORS):
        return [text[i:i + size] for i in range(0, len(text), size)]

    sep = _SEPARATORS[level]
    parts = text.split(sep)
    if len(parts) == 1:
        return _units(text, size, level + 1)

    keep = sep.rstrip() if sep.strip() else ""  # keep the punctuation, drop the whitespace
    out: list[str] = []
    for i, part in enumerate(parts):
        piece = part + (keep if i < len(parts) - 1 else "")
        piece = piece.strip()
        if not piece:
            continue
        out.extend(_units(piece, size, level + 1) if len(piece) > size else [piece])
    return out


def _overlap_tail(text: str, overlap: int) -> str:
    if overlap <= 0 or len(text) <= overlap:
        return ""
    tail = text[-overlap:]
    space = tail.find(" ")
    return tail[space + 1:] if space != -1 else tail


def split_text(text: str, size: int, overlap: int) -> list[str]:
    if size <= 0:
        raise ValueError("size must be > 0")
    overlap = max(0, min(overlap, size // 2))

    text = _normalize(text)
    if not text:
        return []
    if len(text) <= size:
        return [text]

    chunks: list[str] = []
    current = ""
    for unit in _units(text, size):
        if not current:
            current = unit
        elif len(current) + 1 + len(unit) <= size:
            current = f"{current} {unit}"
        else:
            chunks.append(current)
            tail = _overlap_tail(current, overlap)
            candidate = f"{tail} {unit}" if tail else unit
            current = candidate if len(candidate) <= size else unit
    if current:
        chunks.append(current)
    return chunks


def chunk_pages(pages: list[PageText], size: int, overlap: int) -> list[Chunk]:
    """Chunk each page separately so every chunk keeps an exact page number."""
    chunks: list[Chunk] = []
    for page in pages:
        for piece in split_text(page.text, size, overlap):
            if len(piece) < MIN_CHUNK_CHARS:
                continue
            chunks.append(Chunk(index=len(chunks), text=piece, page=page.page))
    return chunks
