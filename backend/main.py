from __future__ import annotations

from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import edge_tts
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from catalog_index import (
    ensure_brand_index,
    get_brand_by_id,
    get_brands_by_ids,
    match_scan_candidates_indexed,
    search_brands_indexed,
)
from config import Settings, get_settings
from data_loader import load_generics, load_kendras, load_verified_brand_ids
from matcher import (
    build_result,
    candidate_to_dict,
    check_expiry_date,
    compute_monthly_savings_total,
    search_kendras,
)
from scanner import ScanError, extract_prescription_info, extract_strip_info
from stock import init_stock_db, router as stock_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure SQLite FTS5 catalog index & small CSVs are ready at startup without keeping 220k rows in RAM."""
    settings = _active_settings()
    try:
        ensure_brand_index(settings.brands_path)
        load_generics(settings.generics_path)
        load_kendras(settings.kendras_path)
        load_verified_brand_ids(settings.verified_brands_path)
        init_stock_db(kendras_path=settings.kendras_path, generics_path=settings.generics_path)
    except Exception:
        # Keep app importable even in isolated test contexts with custom CSV paths.
        pass
    yield


app = FastAPI(
    title="DawaSetu API",
    description="Backend API for DawaSetu medicine strip lookup and Jan Aushadhi generic comparison.",
    version="0.2.0",
    lifespan=lifespan,
)

_startup_settings = get_settings()
_cors_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    *_startup_settings.allowed_origins,
]

# Allow local dev servers, Vercel deployments (*.vercel.app), and any ALLOWED_ORIGINS entries.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^https://[a-zA-Z0-9-]+\.vercel\.app$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(stock_router)


class SavingsItemRequest(BaseModel):
    id: str = Field(..., min_length=1)
    tablets_per_month: int = Field(30, ge=1, le=1000)


class SavingsTotalRequest(BaseModel):
    items: list[SavingsItemRequest] = Field(default_factory=list, max_length=50)
    lang: str = Field("kn", pattern="^(en|kn|hi)$")


class ExpiryCheckRequest(BaseModel):
    expiry_date: str = ""


def _active_settings() -> Settings:
    return get_settings()


async def _read_upload_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    chunk_size = 1024 * 1024
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max(1, max_bytes // (1024 * 1024))
            raise HTTPException(
                status_code=413,
                detail=f"Photo is too large. Maximum allowed size is {max_mb} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@app.get("/health")
def health() -> dict[str, str]:
    """Return service health status for local connectivity checks."""
    return {"status": "ok"}


@app.get("/search")
def search(q: str = Query("", description="Medicine brand or query text")) -> dict[str, Any]:
    """Search known medicines by typed query; returns up to 3 candidates."""
    settings = _active_settings()
    matches = search_brands_indexed(q, settings.brands_path, limit=3)
    if not matches:
        return {"status": "not_found", "candidates": []}
    return {
        "status": "ok",
        "candidates": [candidate_to_dict(item) for item in matches],
    }


async def _read_and_extract_upload(photo: UploadFile, settings: Settings, extractor: Any) -> Any:
    """Read bounded upload bytes, validate/extract via vision, and close the file cleanly."""
    try:
        raw_bytes = await _read_upload_bounded(photo, settings.scan_max_bytes)
        return await extractor(raw_bytes, settings)
    except HTTPException:
        raise
    except ScanError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Could not process uploaded photo. Please try a JPG or PNG photo or use typed search.",
        ) from exc
    finally:
        await photo.close()


@app.post("/scan")
async def scan(photo: UploadFile = File(...)) -> dict[str, Any]:
    """Scan a medicine strip photo, extract brand & strength, and match against CSV data."""
    settings = _active_settings()
    extraction = await _read_and_extract_upload(photo, settings, extract_strip_info)

    expiry_info = check_expiry_date(extraction.expiry_date)
    if not extraction.readable:
        return {
            "status": "not_found",
            "candidates": [],
            "detected_expiry": expiry_info["expiry_date"],
            "expiry_status": expiry_info["expiry_status"],
        }

    matches = match_scan_candidates_indexed(
        brand=extraction.brand,
        strength=extraction.strength,
        brands_path=settings.brands_path,
        limit=3,
    )
    if not matches:
        return {
            "status": "not_found",
            "candidates": [],
            "detected_expiry": expiry_info["expiry_date"],
            "expiry_status": expiry_info["expiry_status"],
        }

    return {
        "status": "ok",
        "candidates": [candidate_to_dict(item) for item in matches],
        "detected_expiry": expiry_info["expiry_date"],
        "expiry_status": expiry_info["expiry_status"],
    }


@app.post("/scan-prescription")
async def scan_prescription(photo: UploadFile = File(...)) -> dict[str, Any]:
    """Scan a prescription photo and return an editable list of medicines without matching or dosage advice."""
    settings = _active_settings()
    medicines = await _read_and_extract_upload(photo, settings, extract_prescription_info)
    return {
        "status": "ok",
        "medicines": [
            {
                "name": med.name,
                "strength": med.strength,
                "instructions": med.instructions,
                "unclear": med.unclear,
            }
            for med in medicines
        ],
    }


@app.get("/result/{brand_id}")
def result(
    brand_id: str,
    tablets_per_month: int = Query(30, ge=1, le=1000),
    lang: str = Query("kn", pattern="^(en|kn|hi)$"),
) -> dict[str, Any]:
    """Return confirmed medicine pricing comparison, savings, audio URL, and warning."""
    settings = _active_settings()
    brands = get_brand_by_id(brand_id, settings.brands_path)
    generics = load_generics(settings.generics_path)
    verified_ids = load_verified_brand_ids(settings.verified_brands_path)
    return build_result(
        brand_id=brand_id,
        tablets_per_month=tablets_per_month,
        brands=brands,
        generics=generics,
        audio_dir=settings.audio_dir,
        lang=lang,
        verified_ids=verified_ids,
    )


@app.post("/savings-total")
def savings_total(payload: SavingsTotalRequest) -> dict[str, Any]:
    """Calculate combined monthly savings across multiple confirmed medicines."""
    settings = _active_settings()
    brands = get_brands_by_ids([item.id for item in payload.items], settings.brands_path)
    generics = load_generics(settings.generics_path)
    verified_ids = load_verified_brand_ids(settings.verified_brands_path)
    items = [(item.id, item.tablets_per_month) for item in payload.items]
    return compute_monthly_savings_total(
        items=items,
        brands=brands,
        generics=generics,
        audio_dir=settings.audio_dir,
        lang=payload.lang,
        verified_ids=verified_ids,
    )


@app.get("/kendras")
def kendras(area: str = Query("", description="Area, city, or pincode filter")) -> dict[str, Any]:
    """Return a list of Jan Aushadhi Kendras filtered by area or pincode."""
    settings = _active_settings()
    records = load_kendras(settings.kendras_path)
    matches = search_kendras(area, records, limit=10)
    return {
        "status": "ok" if matches else "not_found",
        "kendras": matches,
    }


@app.post("/expiry-check")
def expiry_check(payload: ExpiryCheckRequest) -> dict[str, Any]:
    """Evaluate a user-confirmed expiry date string."""
    return check_expiry_date(payload.expiry_date)


@app.get("/audio/{file_path:path}")
def get_audio(file_path: str) -> FileResponse:
    """Serve verified .mp3 audio files from backend/audio when present."""
    settings = _active_settings()
    audio_root = settings.audio_dir.resolve()
    requested = (audio_root / Path(file_path)).resolve()

    if not requested.is_relative_to(audio_root) or requested.suffix.lower() != ".mp3":
        raise HTTPException(status_code=404, detail="Audio file not found.")
    if not requested.is_file():
        raise HTTPException(status_code=404, detail="Audio file not found.")

    return FileResponse(requested, media_type="audio/mpeg")


_TTS_VOICES = {
    "kn": "kn-IN-SapnaNeural",
    "hi": "hi-IN-SwaraNeural",
    "en": "en-IN-NeerjaNeural",
}
_TTS_CACHE: OrderedDict[tuple[str, str], bytes] = OrderedDict()
_TTS_CACHE_MAX = 128


@app.get("/tts")
async def synthesize_tts(
    text: str = Query(..., min_length=1, max_length=800, description="Text to synthesize"),
    lang: str = Query("kn", pattern="^(en|kn|hi)$"),
) -> Response:
    """Synthesize free neural speech (Kannada, Hindi, English) via edge-tts."""
    cleaned = " ".join(text.split())
    if not cleaned:
        raise HTTPException(status_code=400, detail="Text must not be empty.")

    cache_key = (lang, cleaned)
    cached = _TTS_CACHE.get(cache_key)
    if cached is not None:
        _TTS_CACHE.move_to_end(cache_key)
        return Response(
            content=cached,
            media_type="audio/mpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    voice = _TTS_VOICES.get(lang, _TTS_VOICES["kn"])
    try:
        communicator = edge_tts.Communicate(cleaned, voice)
        audio_bytes = bytearray()
        async for chunk in communicator.stream():
            if chunk.get("type") == "audio":
                audio_bytes.extend(chunk["data"])
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Voice synthesis failed.") from exc

    if not audio_bytes:
        raise HTTPException(status_code=502, detail="Empty audio returned by voice service.")

    result_bytes = bytes(audio_bytes)
    _TTS_CACHE[cache_key] = result_bytes
    if len(_TTS_CACHE) > _TTS_CACHE_MAX:
        _TTS_CACHE.popitem(last=False)

    return Response(
        content=result_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )
