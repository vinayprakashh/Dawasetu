from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import shutil
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytesseract
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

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


_HEADER_LINE_RE = re.compile(
    r"^(?:dr\.?|doctor|clinic|hospital|medical\s+centre|medical\s+center|patient(?:\s+name)?|"
    r"name|age|sex|gender|date|phone|ph\.?|mob(?:ile)?|address|reg\.?\s*no\.?|diagnosis|dx|"
    r"c/o|k/c/o|o/e|bp|pulse|temp(?:erature)?|spo2|weight|wt|height|ht|advice|adv|"
    r"follow\s*up|review|signature|sign|rx\s*only)\b[:\-\s]?",
    re.IGNORECASE,
)

_LIST_PREFIX_RE = re.compile(r"^\s*(?:\d{1,2}\s*[.)\-:]|[•*\-])\s*")
_RX_PREFIX_RE = re.compile(r"^\s*r[/x]\.?\s+", re.IGNORECASE)
_FORM_PREFIX_RE = re.compile(
    r"^\s*(?:tab(?:let)?s?|cap(?:sule)?s?|syp|syrup|inj(?:ection)?|susp(?:ension)?|"
    r"gel|drops?|oint(?:ment)?|cream)\.?\s+",
    re.IGNORECASE,
)
_STRENGTH_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|gm|ml|iu|%)"
    r"(?:\s*\+\s*\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|gm|ml|iu|%))*"
    r"(?:\s+(?:SR|ER|DT|CR|XL|MR|XR|DS|Forte))?\b",
    re.IGNORECASE,
)
_INSTRUCTIONS_RE = re.compile(
    r"(?:\b\d\s*-\s*\d\s*-\s*\d\b|"
    r"\b(?:OD|BD|BID|TDS|TID|QID|HS|SOS|PRN|STAT)\b|"
    r"\b(?:once|twice|thrice)\s+(?:a\s+day|daily)\b|"
    r"\b(?:before|after)\s+(?:food|meals?|breakfast|lunch|dinner)\b|"
    r"\b(?:at\s+night|bedtime|morning|evening)\b|"
    r"\b(?:for|x)\s*\d+\s*(?:days?|weeks?|wks?)\b|"
    r"\b\d+\s*(?:tab|tabs|tablet|tablets|cap|caps|ml)\b)",
    re.IGNORECASE,
)
_OCR_NOISE_RE = re.compile(r"[?~|{}\[\]<>]")


def _resolve_tesseract_cmd(settings: Settings) -> str | None:
    """Locate the Tesseract OCR executable across config, PATH, and standard Windows install paths."""
    configured = (settings.tesseract_cmd or "").strip()
    if configured:
        if Path(configured).is_file():
            return configured
        found = shutil.which(configured)
        if found:
            return found

    on_path = shutil.which("tesseract")
    if on_path:
        return on_path

    candidates = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        Path.home() / "AppData" / "Local" / "Tesseract-OCR" / "tesseract.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def _prepare_prescription_image_for_tesseract(prepared_bytes: bytes) -> Image.Image:
    """Convert a validated prescription photo to high-contrast grayscale suitable for Tesseract OCR."""
    with Image.open(BytesIO(prepared_bytes)) as raw_img:
        img = ImageOps.exif_transpose(raw_img).convert("L")
        if img.width < 1600:
            scale = min(2.5, 1600.0 / max(1, img.width))
            new_size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
            img = img.resize(new_size, Image.Resampling.BICUBIC)
        img = ImageOps.autocontrast(img, cutoff=1)
        img = img.filter(ImageFilter.SHARPEN)
        return img


def _extract_lines_from_tesseract_data(data: dict[str, list[Any]]) -> list[tuple[str, float]]:
    """Group pytesseract word-level output into (line_text, mean_confidence) tuples."""
    texts = data.get("text") or []
    confs = data.get("conf") or []
    blocks = data.get("block_num") or []
    pars = data.get("par_num") or []
    lines = data.get("line_num") or []

    grouped: dict[tuple[int, int, int], tuple[list[str], list[float]]] = {}
    count = min(len(texts), len(confs), len(blocks), len(pars), len(lines))
    for i in range(count):
        word = str(texts[i]).strip()
        if not word:
            continue
        key = (int(blocks[i]), int(pars[i]), int(lines[i]))
        words_list, conf_list = grouped.setdefault(key, ([], []))
        words_list.append(word)
        try:
            conf_val = float(confs[i])
        except (TypeError, ValueError):
            conf_val = -1.0
        if conf_val >= 0:
            conf_list.append(conf_val)

    result: list[tuple[str, float]] = []
    for words_list, conf_list in grouped.values():
        line_text = " ".join(words_list).strip()
        if not line_text:
            continue
        mean_conf = sum(conf_list) / len(conf_list) if conf_list else 0.0
        result.append((line_text, mean_conf))
    return result


def _normalize_strength_token(raw_strength: str) -> str:
    collapsed = " ".join(raw_strength.split())
    parts = []
    for part in collapsed.split("+"):
        cleaned = re.sub(r"(\d)\s+(mg|mcg|ug|g|gm|ml|iu|%)\b", r"\1\2", part.strip(), flags=re.IGNORECASE)
        parts.append(cleaned)
    return " + ".join(part for part in parts if part)


def parse_prescription_ocr_lines(lines: list[tuple[str, float]]) -> list[PrescriptionMedicine]:
    """Parse Tesseract OCR lines into editable PrescriptionMedicine rows without guessing."""
    medicines: list[PrescriptionMedicine] = []

    for raw_line, mean_conf in lines:
        line = " ".join(raw_line.split()).strip()
        if not line or sum(ch.isalpha() for ch in line) < 2:
            continue
        if _HEADER_LINE_RE.match(line):
            continue

        line = _LIST_PREFIX_RE.sub("", line).strip()
        line = _RX_PREFIX_RE.sub("", line).strip()
        if not line or _HEADER_LINE_RE.match(line):
            continue

        has_form = False
        form_match = _FORM_PREFIX_RE.match(line)
        if form_match:
            has_form = True
            line = line[form_match.end() :].strip()

        if not line or sum(ch.isalpha() for ch in line) < 2:
            continue

        strength_match = _STRENGTH_RE.search(line)
        instr_match = _INSTRUCTIONS_RE.search(line)

        strength: str | None = None
        instructions: str | None = None

        if strength_match and (not instr_match or strength_match.start() <= instr_match.start()):
            name_part = line[: strength_match.start()].strip(" -:;,.")
            strength = _normalize_strength_token(strength_match.group(0))
            tail = line[strength_match.end() :].strip(" -:;,")
            if tail:
                instructions = tail
        elif instr_match:
            name_part = line[: instr_match.start()].strip(" -:;,.")
            tail = line[instr_match.start() :].strip(" -:;,")
            instructions = tail or None
        else:
            name_part = line.strip(" -:;,.")

        # Ignore non-medicine lines (e.g. clinic taglines or general advice) with no medicine signal.
        has_brand_number = bool(re.search(r"\b[A-Za-z]{2,}\s+\d{1,4}\b", name_part))
        if not (has_form or strength is not None or instr_match is not None or has_brand_number):
            continue

        clean_name = re.sub(r"[^A-Za-z0-9\s\+\-./]", "", name_part).strip()
        name: str | None = clean_name if sum(ch.isalpha() for ch in clean_name) >= 2 else None

        if name is None and strength is None and instructions is None:
            continue

        noisy = bool(_OCR_NOISE_RE.search(raw_line))
        low_conf = 0.0 <= mean_conf < 65.0
        unclear = name is None or strength is None or low_conf or noisy

        medicines.append(
            PrescriptionMedicine(
                name=name,
                strength=strength,
                instructions=instructions,
                unclear=unclear,
            )
        )

    return medicines


def parse_prescription_ocr_text(raw_text: str) -> list[PrescriptionMedicine]:
    """Parse plain newline-separated prescription OCR text into editable rows."""
    lines = [(line, 100.0) for line in raw_text.splitlines() if line.strip()]
    return parse_prescription_ocr_lines(lines)


def _run_tesseract_prescription_sync(
    prepared_bytes: bytes,
    tesseract_cmd: str,
    timeout_seconds: float,
) -> list[tuple[str, float]]:
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    img = _prepare_prescription_image_for_tesseract(prepared_bytes)
    try:
        data = pytesseract.image_to_data(
            img,
            lang="eng",
            config="--oem 3 --psm 6",
            output_type=pytesseract.Output.DICT,
            timeout=timeout_seconds,
        )
    except RuntimeError as exc:
        raise ScanError(
            504,
            "Prescription scan timed out. Please try again or type the medicine name.",
        ) from exc
    except pytesseract.TesseractNotFoundError as exc:
        raise ScanError(
            503,
            "Tesseract OCR is not installed on the server. Install tesseract-ocr or use typed search.",
        ) from exc
    except pytesseract.TesseractError as exc:
        logger.warning("Tesseract OCR failed: %s", type(exc).__name__)
        raise ScanError(
            502,
            "Could not read prescription image with OCR. Please try again or type the medicine name.",
        ) from exc

    return _extract_lines_from_tesseract_data(data)


async def _extract_prescription_tesseract(
    prepared_bytes: bytes,
    settings: Settings,
) -> list[PrescriptionMedicine]:
    tesseract_cmd = _resolve_tesseract_cmd(settings)
    if not tesseract_cmd:
        raise ScanError(
            503,
            "Tesseract OCR is not installed on the server. Install tesseract-ocr or configure GEMINI_API_KEY.",
        )

    lines = await asyncio.to_thread(
        _run_tesseract_prescription_sync,
        prepared_bytes,
        tesseract_cmd,
        settings.scan_timeout_seconds,
    )
    return parse_prescription_ocr_lines(lines)


async def extract_prescription_info(
    raw_bytes: bytes,
    settings: Settings,
) -> list[PrescriptionMedicine]:
    """Validate prescription photo bytes and extract medicine list using Tesseract OCR (or configured mode)."""
    prepared_bytes, mime_type = validate_and_prepare_image(raw_bytes, settings.scan_max_bytes)
    engine = (settings.prescription_ocr_engine or "tesseract").strip().lower()

    if engine == "vision":
        if settings.gemini_api_key:
            raw_text = await _call_gemini_vision(prepared_bytes, mime_type, settings, prompt=_PRESCRIPTION_PROMPT)
        elif settings.openai_api_key:
            raw_text = await _call_openai_vision(prepared_bytes, mime_type, settings, prompt=_PRESCRIPTION_PROMPT)
        else:
            raise ScanError(
                503,
                "Vision API key is not configured. Set GEMINI_API_KEY in backend/.env or use typed search.",
            )
        return parse_prescription_json(raw_text)

    if engine == "hybrid":
        has_vision_key = bool(settings.gemini_api_key or settings.openai_api_key)
        try:
            medicines = await _extract_prescription_tesseract(prepared_bytes, settings)
            if medicines or not has_vision_key:
                return medicines
        except ScanError as exc:
            if exc.status_code != 503 or not has_vision_key:
                raise
        if settings.gemini_api_key:
            raw_text = await _call_gemini_vision(prepared_bytes, mime_type, settings, prompt=_PRESCRIPTION_PROMPT)
        else:
            raw_text = await _call_openai_vision(prepared_bytes, mime_type, settings, prompt=_PRESCRIPTION_PROMPT)
        return parse_prescription_json(raw_text)

    return await _extract_prescription_tesseract(prepared_bytes, settings)
