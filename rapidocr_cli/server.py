"""FastAPI application for `rapidocr serve`."""

from __future__ import annotations

import base64
import binascii
import json
import sys
import threading
from dataclasses import asdict, is_dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from rapidocr_cli import __version__
from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field


def _bundled_path(relative_path: str) -> Path:
    """Resolve a data file in a PyInstaller bundle or a source checkout."""
    candidate = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / relative_path
    if candidate.exists():
        return candidate
    return Path(__file__).resolve().parent / relative_path


def _json_compatible(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if is_dataclass(value):
        return _json_compatible(asdict(value))
    if isinstance(value, dict):
        return {str(k): _json_compatible(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_compatible(item) for item in value]
    return value


app = FastAPI(title="RapidOCR Server", version=__version__)


class OCRRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image: str = Field(..., min_length=1, description="Base64-encoded image bytes")
    use_det: Optional[bool] = None
    use_cls: Optional[bool] = None
    use_rec: Optional[bool] = None
    return_word_box: Optional[bool] = None
    return_single_char_box: Optional[bool] = None
    text_score: Optional[float] = None
    box_thresh: Optional[float] = None
    unclip_ratio: Optional[float] = None


_ocr_engine = None
_ocr_lock = threading.Lock()


def _get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        with _ocr_lock:
            if _ocr_engine is None:
                from rapidocr import RapidOCR

                _ocr_engine = RapidOCR()
    return _ocr_engine


def _decode_base64_image(value: str) -> bytes:
    raw_value = value.strip()
    if raw_value.startswith("data:"):
        _, separator, raw_value = raw_value.partition(",")
        if not separator:
            raise HTTPException(status_code=400, detail="Invalid data URL image value.")

    try:
        image_bytes = base64.b64decode(raw_value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Field 'image' must be valid base64.") from exc

    if not image_bytes:
        raise HTTPException(status_code=400, detail="Decoded image is empty.")

    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=400, detail="Decoded image is not a valid image.") from exc

    return image_bytes


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": jsonable_encoder(exc.errors())})


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    index_path = _bundled_path("web/index.html")
    if not index_path.exists():
        raise HTTPException(status_code=500, detail="Web UI file is missing.")
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


@app.post("/api/ocr")
def ocr(payload: OCRRequest, request: Request) -> Dict[str, Any]:
    if "application/json" not in request.headers.get("content-type", "").lower():
        raise HTTPException(status_code=400, detail="Only application/json is supported.")

    image_bytes = _decode_base64_image(payload.image)
    options = payload.model_dump(exclude={"image"}, exclude_none=True)

    try:
        result = _get_ocr_engine()(image_bytes, **options)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="OCR runtime error.") from exc

    response: Dict[str, Any] = {
        "results": _json_compatible(result.to_json() or []),
        "elapse": float(getattr(result, "elapse", 0.0) or 0.0),
    }
    if getattr(result, "word_results", None):
        response["word_results"] = _json_compatible(result.word_results)
    return response
