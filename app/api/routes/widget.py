from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(prefix="/widget", tags=["Widget"])

_WIDGET_DIR = Path(__file__).resolve().parents[2] / "static" / "widget"

_FILES = {
    "chatbot-widget.js": "application/javascript; charset=utf-8",
    "demo.html": "text/html; charset=utf-8",
}


@router.get("/{filename}", include_in_schema=False)
def serve_widget_file(filename: str):
    media_type = _FILES.get(filename)  # whitelist: no path traversal possible
    if media_type is None:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(
        _WIDGET_DIR / filename,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=300"},
    )
