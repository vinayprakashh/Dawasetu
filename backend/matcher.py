from __future__ import annotations

import calendar
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from data_loader import BrandRecord, GenericRecord, KendraRecord

WARNING_TEXT = "Ask a doctor or pharmacist before switching"

_UNIT_WORDS = frozenset(
    {
        "mg",
        "mcg",
        "ug",
        "g",
        "gm",
        "ml",
        "iu",
        "tab",
        "tabs",
        "tablet",
        "tablets",
        "cap",
        "caps",
        "capsule",
        "capsules",
    }
)

_FORM_ALIASES = {
    "tablets": "tablet",
    "tab": "tablet",
    "tabs": "tablet",
    "capsules": "capsule",
    "cap": "capsule",
    "caps": "capsule",
    "sr tablets": "sr tablet",
    "er tablets": "er tablet",
    "dt tablets": "dt tablet",
    "pr tablets": "pr tablet",
}

_MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def normalize_text(value: str) -> str:
    """Lowercase and collapse consecutive whitespace."""
    return " ".join(value.strip().lower().split())


def normalize_salt(salt: str) -> str:
    """Normalize salt string while keeping combination salts intact as a whole."""
    collapsed = normalize_text(salt)
    parts = [part.strip() for part in collapsed.split("+")]
    return " + ".join(part for part in parts if part)


def normalize_strength(strength: str) -> str:
    """Normalize strength expressions such as '650 mg' -> '650mg' and '500 mg + 125 mg'."""
    collapsed = normalize_text(strength)
    parts = []
    for part in collapsed.split("+"):
        cleaned = re.sub(r"(\d)\s+(mg|mcg|ug|g|gm|ml|iu|%)\b", r"\1\2", part.strip())
        parts.append(cleaned)
    return " + ".join(part for part in parts if part)


def normalize_form(form: str) -> str:
    """Normalize singular/plural dosage form labels without conflating SR/ER/DT variants."""
    collapsed = normalize_text(form)
    return _FORM_ALIASES.get(collapsed, collapsed)


def _extract_numbers(value: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", value)


def _extract_word_tokens(value: str) -> list[str]:
    tokens = re.findall(r"[a-z]+", normalize_text(value))
    return [tok for tok in tokens if tok not in _UNIT_WORDS]


def _word_tokens_match(query_words: list[str], target_text: str) -> bool:
    target_words = _extract_word_tokens(target_text)
    if not query_words:
        return True
    return all(
        any(tw == qw or tw.startswith(qw) for tw in target_words)
        for qw in query_words
    )


def _numbers_match(query_numbers: list[str], target_text: str) -> bool:
    if not query_numbers:
        return True
    target_numbers = set(_extract_numbers(target_text))
    return all(num in target_numbers for num in query_numbers)


def candidate_to_dict(record: BrandRecord) -> dict[str, str]:
    """Serialize a BrandRecord into the API candidate shape."""
    return {
        "id": record.id,
        "brand": record.brand,
        "salt": record.salt,
        "strength": record.strength,
        "form": record.form,
    }


def search_brands(
    query: str,
    brands: list[BrandRecord],
    limit: int = 3,
) -> list[BrandRecord]:
    """Search branded medicines without guessing mismatched numeric strengths."""
    q_norm = normalize_text(query)
    if not q_norm:
        return []

    q_words = _extract_word_tokens(q_norm)
    q_numbers = _extract_numbers(q_norm)
    if not q_words and not q_numbers:
        return []

    scored: list[tuple[int, str, BrandRecord]] = []
    for record in brands:
        brand_norm = normalize_text(record.brand)
        salt_norm = normalize_salt(record.salt)
        strength_norm = normalize_strength(record.strength)
        brand_and_strength = f"{brand_norm} {strength_norm}"
        all_fields = f"{brand_norm} {salt_norm} {strength_norm}"

        if not _numbers_match(q_numbers, brand_and_strength):
            continue

        if brand_norm == q_norm:
            rank = 0
        elif brand_norm.startswith(q_norm):
            rank = 1
        elif q_norm in brand_norm:
            rank = 2
        elif _word_tokens_match(q_words, brand_and_strength):
            rank = 3
        elif _word_tokens_match(q_words, all_fields):
            rank = 4
        else:
            continue

        scored.append((rank, brand_norm, record))

    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored[:limit]]


def _strength_matches_for_scan(scanned_strength: str, record: BrandRecord) -> bool:
    scanned_norm = normalize_strength(scanned_strength)
    record_strength_norm = normalize_strength(record.strength)
    if not scanned_norm:
        return False
    if scanned_norm == record_strength_norm:
        return True

    # Handle printed combination shorthand like "625mg" for "500mg + 125mg"
    # only when the brand itself carries that combined number and strengths sum to it.
    if "+" in record.strength:
        scanned_nums = _extract_numbers(scanned_norm)
        record_nums = _extract_numbers(record_strength_norm)
        if len(scanned_nums) == 1 and len(record_nums) > 1:
            try:
                scanned_total = Decimal(scanned_nums[0])
                component_sum = sum(Decimal(num) for num in record_nums)
            except Exception:
                return False
            brand_nums = set(_extract_numbers(record.brand))
            if scanned_total == component_sum and scanned_nums[0] in brand_nums:
                return True
    return False


def match_scan_candidates(
    brand: str | None,
    strength: str | None,
    brands: list[BrandRecord],
    limit: int = 3,
) -> list[BrandRecord]:
    """Match vision-extracted brand and strength strictly against brands.csv."""
    if not brand or not strength:
        return []

    brand_norm = normalize_text(brand)
    brand_words = _extract_word_tokens(brand_norm)
    if not brand_words:
        return []

    scored: list[tuple[int, str, BrandRecord]] = []
    for record in brands:
        if not _strength_matches_for_scan(strength, record):
            continue

        record_brand_norm = normalize_text(record.brand)
        if not _word_tokens_match(brand_words, record_brand_norm):
            continue

        if record_brand_norm == brand_norm:
            rank = 0
        elif record_brand_norm.startswith(brand_norm) or brand_norm.startswith(record_brand_norm):
            rank = 1
        else:
            rank = 2
        scored.append((rank, record_brand_norm, record))

    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored[:limit]]


def match_generic(brand: BrandRecord, generics: list[GenericRecord]) -> GenericRecord | None:
    """Find an exact Jan Aushadhi generic where salt, strength, and form all agree."""
    target_salt = normalize_salt(brand.salt)
    target_strength = normalize_strength(brand.strength)
    target_form = normalize_form(brand.form)

    for generic in generics:
        if (
            normalize_salt(generic.salt) == target_salt
            and normalize_strength(generic.strength) == target_strength
            and normalize_form(generic.form) == target_form
        ):
            return generic
    return None


def _round_currency(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _is_safe_audio_id(brand_id: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]+", brand_id))


def resolve_audio_urls(brand_id: str, audio_dir: Path) -> dict[str, str | None]:
    """Return audio URLs only for languages whose .mp3 recording exists on disk."""
    if not _is_safe_audio_id(brand_id):
        return {"kn": None, "hi": None}

    kn_file = audio_dir / f"{brand_id}.mp3"
    hi_file = audio_dir / "hi" / f"{brand_id}.mp3"

    return {
        "kn": f"/audio/{brand_id}.mp3" if kn_file.is_file() else None,
        "hi": f"/audio/hi/{brand_id}.mp3" if hi_file.is_file() else None,
    }


def _not_found_result(brand: BrandRecord | None = None) -> dict[str, Any]:
    return {
        "status": "not_found",
        "brand": brand.brand if brand else None,
        "salt": brand.salt if brand else None,
        "strength": brand.strength if brand else None,
        "form": brand.form if brand else None,
        "brand_price_per_tablet": None,
        "generic_price_per_tablet": None,
        "saving_per_tablet": None,
        "monthly_saving": None,
        "audio_url": None,
        "audio_urls": {"kn": None, "hi": None},
        "display_text": None,
        "share_text": None,
        "warning": WARNING_TEXT,
    }


def build_result(
    brand_id: str,
    tablets_per_month: int,
    brands: list[BrandRecord],
    generics: list[GenericRecord],
    audio_dir: Path,
    lang: str = "kn",
) -> dict[str, Any]:
    """Calculate exact per-tablet and monthly savings for a confirmed brand ID."""
    brand = next((item for item in brands if item.id == brand_id), None)
    if brand is None:
        return _not_found_result(None)

    generic = match_generic(brand, generics)
    if generic is None:
        return _not_found_result(brand)

    brand_ppt = _round_currency(Decimal(str(brand.mrp)) / Decimal(brand.pack_size))
    generic_ppt = _round_currency(Decimal(str(generic.price)) / Decimal(generic.pack_size))
    saving_ppt = _round_currency(brand_ppt - generic_ppt)
    monthly_saving = _round_currency(saving_ppt * Decimal(tablets_per_month))

    audio_urls = resolve_audio_urls(brand.id, audio_dir)
    selected_lang = "hi" if normalize_text(lang) == "hi" else "kn"
    audio_url = audio_urls[selected_lang]

    b_str = f"{brand_ppt:.2f}"
    g_str = f"{generic_ppt:.2f}"
    s_str = f"{saving_ppt:.2f}"
    m_str = f"{monthly_saving:.2f}"

    display_text = {
        "en": (
            f"Jan Aushadhi generic for {brand.brand} ({brand.salt} {brand.strength} {brand.form}) "
            f"is ₹{g_str} per tablet instead of ₹{b_str}. "
            f"Saving: ₹{s_str} per tablet, ₹{m_str} per month ({tablets_per_month} tablets). "
            f"{WARNING_TEXT}."
        ),
        "kn": (
            f"{brand.brand} ({brand.salt} {brand.strength}) ಬದಲು ಜನೌಷಧಿ ಜೆನೆರಿಕ್ ಬೆಲೆ ಪ್ರತಿ ಮಾತ್ರೆಗೆ ₹{g_str} "
            f"(ಬ್ರಾಂಡ್ ಬೆಲೆ ₹{b_str}). ಪ್ರತಿ ಮಾತ್ರೆಗೆ ₹{s_str} ಉಳಿತಾಯ, "
            f"ತಿಂಗಳಿಗೆ ({tablets_per_month} ಮಾತ್ರೆಗಳು) ₹{m_str} ಉಳಿತಾಯ. "
            f"ಬದಲಾಯಿಸುವ ಮೊದಲು ವೈದ್ಯರು ಅಥವಾ ಫಾರ್ಮಸಿಸ್ಟ್ ಅವರನ್ನು ಕೇಳಿ."
        ),
        "hi": (
            f"{brand.brand} ({brand.salt} {brand.strength}) के लिए जन औषधि जेनेरिक की कीमत प्रति गोली ₹{g_str} है "
            f"(ब्रांड कीमत ₹{b_str})। प्रति गोली ₹{s_str} की बचत, "
            f"महीने में ({tablets_per_month} गोलियां) ₹{m_str} की बचत। "
            f"बदलने से पहले डॉक्टर या फार्मासिस्ट से पूछें।"
        ),
    }

    if normalize_text(lang) == "kn":
        share_text = (
            f"DawaSetu ಉಳಿತಾಯ ಮಾಹಿತಿ\n"
            f"ಔಷಧಿ: {brand.brand}\n"
            f"ಜೆನೆರಿಕ್: {brand.salt} {brand.strength} ({brand.form})\n"
            f"ಬ್ರಾಂಡ್ ಬೆಲೆ: ₹{b_str}/ಮಾತ್ರೆ | ಜನ ಔಷಧಿ: ₹{g_str}/ಮಾತ್ರೆ\n"
            f"ಉಳಿತಾಯ: ₹{s_str}/ಮಾತ್ರೆ (ತಿಂಗಳಿಗೆ {tablets_per_month} ಮಾತ್ರೆಗಳಿಗೆ ₹{m_str})\n"
            f"ಸೂಚನೆ: {WARNING_TEXT}."
        )
    else:
        share_text = (
            f"DawaSetu Savings Check\n"
            f"Medicine: {brand.brand}\n"
            f"Generic: {brand.salt} {brand.strength} ({brand.form})\n"
            f"Brand: ₹{b_str}/tablet | Jan Aushadhi: ₹{g_str}/tablet\n"
            f"Saving: ₹{s_str}/tablet (₹{m_str}/month for {tablets_per_month} tablets)\n"
            f"Note: {WARNING_TEXT}."
        )

    return {
        "status": "ok",
        "brand": brand.brand,
        "salt": brand.salt,
        "strength": brand.strength,
        "form": brand.form,
        "brand_price_per_tablet": float(brand_ppt),
        "generic_price_per_tablet": float(generic_ppt),
        "saving_per_tablet": float(saving_ppt),
        "monthly_saving": float(monthly_saving),
        "audio_url": audio_url,
        "audio_urls": audio_urls,
        "display_text": display_text,
        "share_text": share_text,
        "warning": WARNING_TEXT,
    }


def compute_monthly_savings_total(
    items: list[tuple[str, int]],
    brands: list[BrandRecord],
    generics: list[GenericRecord],
    audio_dir: Path,
    lang: str = "kn",
) -> dict[str, Any]:
    """Compute itemized and combined monthly savings across confirmed medicines."""
    results: list[dict[str, Any]] = []
    total = Decimal("0.00")
    matched_count = 0

    for brand_id, tablets_per_month in items:
        item_result = build_result(
            brand_id=brand_id,
            tablets_per_month=tablets_per_month,
            brands=brands,
            generics=generics,
            audio_dir=audio_dir,
            lang=lang,
        )
        item_entry = {"id": brand_id, "tablets_per_month": tablets_per_month, **item_result}
        results.append(item_entry)
        if item_result["status"] == "ok" and item_result["monthly_saving"] is not None:
            total += Decimal(str(item_result["monthly_saving"]))
            matched_count += 1

    total_rounded = _round_currency(total)
    return {
        "status": "ok" if matched_count > 0 else "not_found",
        "matched_count": matched_count,
        "total_monthly_saving": float(total_rounded),
        "items": results,
        "warning": WARNING_TEXT,
    }


def search_kendras(
    area: str,
    kendras: list[KendraRecord],
    limit: int = 10,
) -> list[dict[str, str]]:
    """Filter Jan Aushadhi Kendras by area, city, address, or pincode."""
    q = normalize_text(area)
    if not q:
        matches = kendras[:limit]
    else:
        matches = [
            k
            for k in kendras
            if q in normalize_text(k.area)
            or q in normalize_text(k.city)
            or q in normalize_text(k.address)
            or q in normalize_text(k.name)
            or q in normalize_text(k.pincode)
        ][:limit]

    return [
        {
            "id": k.id,
            "name": k.name,
            "area": k.area,
            "city": k.city,
            "address": k.address,
            "pincode": k.pincode,
        }
        for k in matches
    ]


def _normalize_year(year_str: str) -> int:
    year = int(year_str)
    if len(year_str) == 2:
        return 2000 + year
    return year


def check_expiry_date(raw_expiry: str | None, reference_date: date | None = None) -> dict[str, Any]:
    """Deterministically evaluate a printed or user-confirmed expiry date without guessing."""
    if not raw_expiry or not raw_expiry.strip():
        return {
            "expiry_date": None,
            "parsed_date": None,
            "expiry_status": "unconfirmed",
            "days_remaining": None,
            "message": "No expiry date read. Please check the strip carefully.",
        }

    cleaned = raw_expiry.strip()
    stripped = re.sub(r"(?i)^(exp|expiry|use before|best before)[:.\s-]*", "", cleaned).strip()
    today = reference_date or date.today()
    parsed: date | None = None

    # DD/MM/YYYY or DD-MM-YYYY
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})", stripped)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), _normalize_year(m.group(3))
        if 1 <= month <= 12:
            last_day = calendar.monthrange(year, month)[1]
            if 1 <= day <= last_day:
                parsed = date(year, month, day)

    # MM/YYYY or MM/YY
    if parsed is None:
        m = re.fullmatch(r"(\d{1,2})[/.\-](\d{2}|\d{4})", stripped)
        if m:
            month, year = int(m.group(1)), _normalize_year(m.group(2))
            if 1 <= month <= 12:
                last_day = calendar.monthrange(year, month)[1]
                parsed = date(year, month, last_day)

    # YYYY-MM or YYYY/MM
    if parsed is None:
        m = re.fullmatch(r"(\d{4})[/.\-](\d{1,2})", stripped)
        if m:
            year, month = int(m.group(1)), int(m.group(2))
            if 1 <= month <= 12:
                last_day = calendar.monthrange(year, month)[1]
                parsed = date(year, month, last_day)

    # MMM YYYY or MMM-YY or MMM/YYYY
    if parsed is None:
        m = re.fullmatch(r"([A-Za-z]{3,9})[\s/.\-]+(\d{2}|\d{4})", stripped)
        if m:
            month_num = _MONTH_MAP.get(m.group(1).lower())
            if month_num is not None:
                year = _normalize_year(m.group(2))
                last_day = calendar.monthrange(year, month_num)[1]
                parsed = date(year, month_num, last_day)

    if parsed is None:
        return {
            "expiry_date": cleaned,
            "parsed_date": None,
            "expiry_status": "unconfirmed",
            "days_remaining": None,
            "message": "Could not confirm the expiry date format. Please check the strip directly.",
        }

    days_remaining = (parsed - today).days
    if days_remaining < 0:
        status = "expired"
        message = f"Warning: Medicine expired ({cleaned}). Do not use."
    elif days_remaining <= 60:
        status = "expiring_soon"
        message = f"Caution: Medicine expires soon ({cleaned}, {days_remaining} days left)."
    else:
        status = "valid"
        message = f"Expiry date confirmed ({cleaned})."

    return {
        "expiry_date": cleaned,
        "parsed_date": parsed.isoformat(),
        "expiry_status": status,
        "days_remaining": days_remaining,
        "message": message,
    }
