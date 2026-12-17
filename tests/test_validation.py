import io
import zipfile

import pytest

from app.services.file_validation import FileValidationError, sanitize_filename, validate_upload

ALLOWED = {"pdf", "docx", "txt"}
MB = 1024 * 1024


def make_docx_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:document/>")
    return buf.getvalue()


def test_valid_txt():
    info = validate_upload("notes.txt", b"hello", MB, ALLOWED)
    assert info.extension == "txt" and info.content_type == "text/plain"


def test_valid_pdf_and_docx():
    assert validate_upload("a.PDF", b"%PDF-1.7 ...", MB, ALLOWED).extension == "pdf"
    assert validate_upload("a.docx", make_docx_bytes(), MB, ALLOWED).extension == "docx"


@pytest.mark.parametrize("name", ["virus.exe", "noext", "archive.zip", "script.php"])
def test_bad_extension_rejected(name):
    with pytest.raises(FileValidationError) as e:
        validate_upload(name, b"data", MB, ALLOWED)
    assert e.value.status_code == 415


def test_empty_file_rejected():
    with pytest.raises(FileValidationError) as e:
        validate_upload("a.txt", b"", MB, ALLOWED)
    assert e.value.status_code == 400


def test_too_large_rejected():
    with pytest.raises(FileValidationError) as e:
        validate_upload("a.txt", b"x" * (MB + 1), MB, ALLOWED)
    assert e.value.status_code == 413


def test_fake_pdf_rejected():
    with pytest.raises(FileValidationError):
        validate_upload("a.pdf", b"this is not a pdf", MB, ALLOWED)


def test_fake_docx_rejected():
    with pytest.raises(FileValidationError):
        validate_upload("a.docx", b"not a zip", MB, ALLOWED)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("other.txt", "x")
    with pytest.raises(FileValidationError):
        validate_upload("a.docx", buf.getvalue(), MB, ALLOWED)


def test_binary_txt_rejected():
    with pytest.raises(FileValidationError):
        validate_upload("a.txt", b"abc\x00\x01\x02", MB, ALLOWED)


def test_filename_sanitized():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\Users\\me\\report.pdf") == "report.pdf"
    assert sanitize_filename("") == "unnamed"
    assert len(sanitize_filename("a" * 400 + ".pdf")) <= 255
