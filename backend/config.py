from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    openai_api_key: str
    openai_vision_model: str
    prescription_ocr_engine: str
    tesseract_cmd: str
    scan_max_bytes: int
    scan_timeout_seconds: float
    allowed_origins: tuple[str, ...]
    audio_dir: Path
    brands_path: Path
    generics_path: Path
    kendras_path: Path
    verified_brands_path: Path


def _parse_csv_env(name: str) -> tuple[str, ...]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return ()
    return tuple(item.strip().rstrip("/") for item in raw.split(",") if item.strip())


def _parse_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
        return value if value > 0 else default
    except ValueError:
        return default


def _parse_float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
        return value if value > 0 else default
    except ValueError:
        return default


def get_settings() -> Settings:
    """Load runtime configuration from environment / backend/.env."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    default_rx_engine = "vision" if (gemini_key or openai_key) else "tesseract"
    rx_engine = os.getenv("PRESCRIPTION_OCR_ENGINE", default_rx_engine).strip().lower()
    if rx_engine not in {"tesseract", "hybrid", "vision"}:
        rx_engine = default_rx_engine

    return Settings(
        gemini_api_key=gemini_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        openai_api_key=openai_key,
        openai_vision_model=os.getenv("OPENAI_VISION_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        prescription_ocr_engine=rx_engine,
        tesseract_cmd=os.getenv("TESSERACT_CMD", "").strip(),
        scan_max_bytes=_parse_int_env("SCAN_MAX_BYTES", 10 * 1024 * 1024),
        scan_timeout_seconds=_parse_float_env("SCAN_TIMEOUT_SECONDS", 25.0),
        allowed_origins=_parse_csv_env("ALLOWED_ORIGINS"),
        audio_dir=BACKEND_DIR / "audio",
        brands_path=BACKEND_DIR / "brands.csv",
        generics_path=BACKEND_DIR / "generics.csv",
        kendras_path=BACKEND_DIR / "kendras.csv",
        verified_brands_path=BACKEND_DIR / "verified_brands.csv",
    )
