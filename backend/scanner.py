from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from io import BytesIO
from typing import Any

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from config import Settings

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}

_VISION_PROMPT = """You are reading a printed medicine strip photograph.
Extract ONLY the printed brand name, strength, and expiry date if clearly visible.

Return ONLY a valid JSON object with these exact keys:
{
  "brand": string or null,
  "strength": string or null,
  "expiry_date": string or null,
  "readable": boolean,
  "confidence": "high" | "medium" | "low"
}

Strict rules:
- Do NOT supply salts, active ingredients, generic names, prices, or dosage advice.
- Never guess blurry, cut-off, obscured, or uncertain text.
- If the image is not a medicine strip or either the brand name or strength cannot be read clearly, set "readable": false, "confidence": "low", "brand": null, and "strength": null.
- For "expiry_date", return the exact printed expiry string (such as "08/2027" or "AUG 2027") ONLY if clearly readable, otherwise null."""


class ScanError(Exception):
    """Error raised during strip photo validation or vision extraction."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class ScanExtraction:
    brand: str | None
    strength: str | None
    expiry_date: str | None
    readable: bool


def validate_and_prepare_image(raw_bytes: bytes, max_bytes: int) -> tuple[bytes, str]:
    """Validate uploaded bytes as a supported image and downscale oversized photos."""
    if not raw_bytes:
        raise ScanError(400, "Uploaded photo is empty.")
    if len(raw_bytes) > max_bytes:
        max_mb = max(1, max_bytes // (1024 * 1024))
        raise ScanError(413, f"Photo is too large. Maximum allowed size is {max_mb} MB.")

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise ScanError(
            415,
            "Unsupported or invalid image file. Please upload a JPG, PNG, or WEBP photo.",
        ) from exc

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ScanError(
                    415,
                    "Unsupported image format. Please upload a JPG, PNG, or WEBP photo.",
                )

            img = ImageOps.exif_transpose(img)
            if max(img.size) > 1600:
                img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)

            if fmt in {"JPEG", "MPO"} or img.mode not in {"RGB", "RGBA"}:
                if img.mode != "RGB":
                    img = img.convert("RGB")
                out = BytesIO()
                img.save(out, format="JPEG", quality=88)
                return out.getvalue(), "image/jpeg"

            if fmt == "WEBP":
                out = BytesIO()
                img.save(out, format="WEBP", quality=88)
                return out.getvalue(), "image/webp"

            out = BytesIO()
            img.save(out, format="PNG")
            return out.getvalue(), "image/png"
    except ScanError:
        raise
    except Exception as exc:
        raise ScanError(415, "Could not decode uploaded image.") from exc


def parse_vision_json(raw_text: str) -> ScanExtraction:
    """Parse vision JSON strictly; ignore any extra keys and reject unsure reads."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    try:
        data: Any = json.loads(cleaned)
    except json.JSONDecodeError:
        return ScanExtraction(brand=None, strength=None, expiry_date=None, readable=False)

    if not isinstance(data, dict):
        return ScanExtraction(brand=None, strength=None, expiry_date=None, readable=False)

    readable = data.get("readable") is True
    confidence = str(data.get("confidence", "")).strip().lower()
    raw_brand = data.get("brand")
    raw_strength = data.get("strength")
    raw_expiry = data.get("expiry_date")

    brand = raw_brand.strip() if isinstance(raw_brand, str) and raw_brand.strip() else None
    strength = (
        raw_strength.strip() if isinstance(raw_strength, str) and raw_strength.strip() else None
    )
    expiry_date = (
        raw_expiry.strip() if isinstance(raw_expiry, str) and raw_expiry.strip() else None
    )

    if not readable or confidence not in {"high", "medium"} or not brand or not strength:
        return ScanExtraction(
            brand=None,
            strength=None,
            expiry_date=expiry_date,
            readable=False,
        )

    return ScanExtraction(
        brand=brand,
        strength=strength,
        expiry_date=expiry_date,
        readable=True,
    )


async def _call_gemini_vision(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": _VISION_PROMPT},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }
    headers = {"x-goog-api-key": settings.gemini_api_key}

    try:
        async with httpx.AsyncClient(timeout=settings.scan_timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        raise ScanError(504, "Strip scan timed out. Please try again or use typed search.") from exc
    except httpx.HTTPError as exc:
        raise ScanError(502, "Vision service unavailable. Please use typed search.") from exc

    if response.status_code != 200:
        raise ScanError(502, "Vision service returned an error. Please use typed search.")

    try:
        body = response.json()
        return body["candidates"][0]["content"]["parts"][0]["text"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        return "{}"


async def _call_openai_vision(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
) -> str:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": settings.openai_vision_model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _VISION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                    },
                ],
            }
        ],
    }
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}

    try:
        async with httpx.AsyncClient(timeout=settings.scan_timeout_seconds) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                json=payload,
                headers=headers,
            )
    except httpx.TimeoutException as exc:
        raise ScanError(504, "Strip scan timed out. Please try again or use typed search.") from exc
    except httpx.HTTPError as exc:
        raise ScanError(502, "Vision service unavailable. Please use typed search.") from exc

    if response.status_code != 200:
        raise ScanError(502, "Vision service returned an error. Please use typed search.")

    try:
        body = response.json()
        return body["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        return "{}"


async def extract_strip_info(
    raw_bytes: bytes,
    settings: Settings,
) -> ScanExtraction:
    """Validate strip photo bytes and extract only brand, strength, and optional expiry via vision API."""
    prepared_bytes, mime_type = validate_and_prepare_image(raw_bytes, settings.scan_max_bytes)

    if settings.gemini_api_key:
        raw_text = await _call_gemini_vision(prepared_bytes, mime_type, settings)
    elif settings.openai_api_key:
        raw_text = await _call_openai_vision(prepared_bytes, mime_type, settings)
    else:
        raise ScanError(
            503,
            "Vision API key is not configured. Set GEMINI_API_KEY in backend/.env or use typed search.",
        )

    return parse_vision_json(raw_text)
