"""Upload validation. Pure Python: no app/config imports, so it is easy to test."""
import codecs
import io
import os
import zipfile
from dataclasses import dataclass

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
}

MAX_OFFICE_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # zip-bomb guard


class FileValidationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class ValidatedFile:
    filename: str       # sanitized display name
    extension: str      # without dot, lowercase
    content_type: str


def sanitize_filename(name: str) -> str:
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    if not name:
        return "unnamed"
    stem, ext = os.path.splitext(name)
    if len(name) > 255:
        stem = stem[: 255 - len(ext)]
        name = stem + ext
    return name


def validate_upload(
    filename: str,
    data: bytes,
    max_bytes: int,
    allowed_extensions: set[str],
) -> ValidatedFile:
    clean_name = sanitize_filename(filename)
    ext = os.path.splitext(clean_name)[1].lower().lstrip(".")

    if not ext or ext not in allowed_extensions or ext not in CONTENT_TYPES:
        allowed = ", ".join(sorted(allowed_extensions & set(CONTENT_TYPES)))
        raise FileValidationError(
            f"Unsupported file type '.{ext}'. Allowed: {allowed}", 415
        )

    if len(data) == 0:
        raise FileValidationError("The uploaded file is empty", 400)

    if len(data) > max_bytes:
        raise FileValidationError(
            f"File is too large. Maximum size is {max_bytes // (1024 * 1024)} MB", 413
        )

    # Check real content, not just the extension the client claims.
    if ext == "pdf":
        if b"%PDF-" not in data[:1024]:
            raise FileValidationError("File content is not a valid PDF", 400)

    elif ext in ("docx", "xlsx"):
        main_part = "word/document.xml" if ext == "docx" else "xl/workbook.xml"
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
                if main_part not in names:
                    raise FileValidationError(f"File content is not a valid {ext.upper()}", 400)
                if sum(i.file_size for i in zf.infolist()) > MAX_OFFICE_UNCOMPRESSED_BYTES:
                    raise FileValidationError(f"{ext.upper()} is too large when uncompressed", 413)
        except zipfile.BadZipFile:
            raise FileValidationError(f"File content is not a valid {ext.upper()}", 400)

    else:
        has_utf16_bom = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
        if b"\x00" in data[:8192] and not has_utf16_bom:
            raise FileValidationError("File looks binary, not plain text", 400)

    return ValidatedFile(
        filename=clean_name,
        extension=ext,
        content_type=CONTENT_TYPES[ext],
    )
