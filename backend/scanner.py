from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from io import BytesIO
from typing import Any

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from config import Settings

logger = logging.getLogger(__name__)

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

_PRESCRIPTION_PROMPT = """You are reading a doctor's prescription photograph.
Extract ONLY the prescribed medicines written on the prescription. Do NOT include patient details, doctor headers, diagnoses, vitals, or general advice (such as rest or fluid intake).

Return ONLY a valid JSON object with this exact shape:
{
  "medicines": [
    {
      "name": string or null,
      "strength": string or null,
      "instructions": string or null,
      "unclear": boolean
    }
  ]
}

Strict rules:
- Never guess, complete, or infer blurry, cut-off, or illegible handwriting. Use null for any unreadable field and set "unclear": true.
- Do NOT supply salts, active ingredients, generic substitutes, prices, or your own dosage advice.
- For "instructions", copy ONLY the dosing frequency/route/duration as written on the prescription for that medicine, or null if missing or unreadable.
- Set "unclear": true whenever any part of the medicine name, strength, or instructions is uncertain or hard to read.
- If no medicines are visible or readable, return {"medicines": []}."""


class ScanError(Exception):
    """Error raised during strip or prescription photo validation or vision extraction."""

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


@dataclass(frozen=True)
class PrescriptionMedicine:
    name: str | None
    strength: str | None
    instructions: str | None
    unclear: bool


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


def _strip_markdown_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _clean_optional_text(value: Any) -> str | None:
    if isinstance(value, str):
        trimmed = value.strip()
        return trimmed or None
    return None


def parse_vision_json(raw_text: str) -> ScanExtraction:
    """Parse vision JSON strictly; ignore any extra keys and reject unsure reads."""
    cleaned = _strip_markdown_fences(raw_text)

    try:
        data: Any = json.loads(cleaned)
    except json.JSONDecodeError:
        return ScanExtraction(brand=None, strength=None, expiry_date=None, readable=False)

    if not isinstance(data, dict):
        return ScanExtraction(brand=None, strength=None, expiry_date=None, readable=False)

    readable = data.get("readable") is True
    confidence = str(data.get("confidence", "")).strip().lower()
    brand = _clean_optional_text(data.get("brand"))
    strength = _clean_optional_text(data.get("strength"))
    expiry_date = _clean_optional_text(data.get("expiry_date"))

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


def parse_prescription_json(raw_text: str) -> list[PrescriptionMedicine]:
    """Parse prescription vision JSON strictly into editable medicine rows without guessing."""
    cleaned = _strip_markdown_fences(raw_text)

    try:
        data: Any = json.loads(cleaned)
    except json.JSONDecodeError:
        return []

    raw_items: Any = None
    if isinstance(data, dict):
        raw_items = data.get("medicines")
    elif isinstance(data, list):
        raw_items = data

    if not isinstance(raw_items, list):
        return []

    medicines: list[PrescriptionMedicine] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = _clean_optional_text(item.get("name"))
        strength = _clean_optional_text(item.get("strength"))
        instructions = _clean_optional_text(item.get("instructions"))
        if name is None and strength is None and instructions is None:
            continue
        unclear = item.get("unclear") is True or name is None
        medicines.append(
            PrescriptionMedicine(
                name=name,
                strength=strength,
                instructions=instructions,
                unclear=unclear,
            )
        )
    return medicines


def _extract_provider_error_message(response: httpx.Response) -> str:
    """Return a concise, single-line provider error message without request headers or payloads."""
    raw_message = ""
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                raw_message = str(err.get("message") or err.get("status") or "")
            elif isinstance(err, str):
                raw_message = err
            elif data.get("message"):
                raw_message = str(data.get("message"))
    except ValueError:
        raw_message = ""

    if not raw_message:
        raw_message = getattr(response, "text", "") or ""

    normalized = " ".join(str(raw_message).split())
    return (normalized[:300] if normalized else "empty error response")


async def _post_vision_request(
    provider: str,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_seconds: float,
) -> Any:
    """Send a vision API request and log provider status/errors without keys or image data."""
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        logger.warning("Vision provider %s timed out after %.1fs", provider, timeout_seconds)
        raise ScanError(504, "Strip scan timed out. Please try again or use typed search.") from exc
    except httpx.HTTPError as exc:
        logger.warning("Vision provider %s request failed (%s)", provider, type(exc).__name__)
        raise ScanError(502, "Vision service unavailable. Please use typed search.") from exc

    if response.status_code != 200:
        err_msg = _extract_provider_error_message(response)
        logger.warning(
            "Vision provider %s returned status %s: %s",
            provider,
            response.status_code,
            err_msg,
        )
        raise ScanError(502, "Vision service returned an error. Please use typed search.")

    try:
        return response.json()
    except ValueError:
        return {}


async def _call_gemini_vision(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
    prompt: str = _VISION_PROMPT,
) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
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
    body = await _post_vision_request(
        "gemini", url, payload, headers, settings.scan_timeout_seconds
    )
    try:
        return body["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        return "{}"


async def _call_openai_vision(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
    prompt: str = _VISION_PROMPT,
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
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                    },
                ],
            }
        ],
    }
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    body = await _post_vision_request(
        "openai",
        "https://api.openai.com/v1/chat/completions",
        payload,
        headers,
        settings.scan_timeout_seconds,
    )
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return "{}"


async def _run_vision_prompt(
    raw_bytes: bytes,
    settings: Settings,
    prompt: str,
) -> str:
    prepared_bytes, mime_type = validate_and_prepare_image(raw_bytes, settings.scan_max_bytes)

    if settings.gemini_api_key:
        return await _call_gemini_vision(prepared_bytes, mime_type, settings, prompt=prompt)
    if settings.openai_api_key:
        return await _call_openai_vision(prepared_bytes, mime_type, settings, prompt=prompt)
    raise ScanError(
        503,
        "Vision API key is not configured. Set GEMINI_API_KEY in backend/.env or use typed search.",
    )


async def extract_strip_info(
    raw_bytes: bytes,
    settings: Settings,
) -> ScanExtraction:
    """Validate strip photo bytes and extract only brand, strength, and optional expiry via vision API."""
    raw_text = await _run_vision_prompt(raw_bytes, settings, _VISION_PROMPT)
    return parse_vision_json(raw_text)


async def extract_prescription_info(
    raw_bytes: bytes,
    settings: Settings,
) -> list[PrescriptionMedicine]:
    """Validate prescription photo bytes and extract medicine list without guessing or dosage advice."""
    raw_text = await _run_vision_prompt(raw_bytes, settings, _PRESCRIPTION_PROMPT)
    return parse_prescription_json(raw_text)
