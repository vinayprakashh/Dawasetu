from __future__ import annotations

import calendar
from collections import defaultdict
from collections.abc import Mapping, Sequence, Set as AbstractSet
from dataclasses import dataclass
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from data_loader import BrandRecord, GenericRecord, KendraRecord, load_salt_aliases

WARNING_TEXT = "Ask a doctor or pharmacist before switching"
UNVERIFIED_COMPOSITION_TEXT = "We could not verify the full composition. Ask a pharmacist."
_WORD_RE = re.compile(r"[a-z]+")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")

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

_PHARMACOPOEIA_RE = re.compile(r"\b(?:ip|bp|usp)\b", re.IGNORECASE)
_PUNCT_RE = re.compile(r"[^\w\s+/%.-]")
_STRENGTH_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(mg|mcg|ug|g|gm|iu|%)\s*(?:/\s*(\d+(?:\.\d+)?)\s*(ml))?\s*$"
)
_STRENGTH_UNIT_MAP = {
    "ug": "mcg",
    "gm": "g",
}

_FORM_ALIASES = {
    "tablet": "tablet",
    "tablets": "tablet",
    "tab": "tablet",
    "tabs": "tablet",
    "film coated tablet": "tablet",
    "film coated tablets": "tablet",
    "film coated tab": "tablet",
    "film coated tabs": "tablet",
    "fc tablet": "tablet",
    "fc tablets": "tablet",
    "capsule": "capsule",
    "capsules": "capsule",
    "cap": "capsule",
    "caps": "capsule",
    "syrup": "syrup",
    "syrups": "syrup",
    "suspension": "suspension",
    "oral suspension": "suspension",
    "drops": "drops",
    "drop": "drops",
    "oral drops": "drops",
    "chewable tablet": "chewable tablet",
    "chewable tablets": "chewable tablet",
    "tablet chewable": "chewable tablet",
    "dispersible tablet": "dt tablet",
    "dispersible tablets": "dt tablet",
    "tablet dispersible": "dt tablet",
    "dt tablet": "dt tablet",
    "dt tablets": "dt tablet",
    "tablet dt": "dt tablet",
    "odt": "odt tablet",
    "odt tablet": "odt tablet",
    "odt tablets": "odt tablet",
    "orally disintegrating tablet": "odt tablet",
    "orally disintegrating tablets": "odt tablet",
    "md tablet": "odt tablet",
    "md tablets": "odt tablet",
    "tablet md": "odt tablet",
    "sr tablet": "sr tablet",
    "sr tablets": "sr tablet",
    "tablet sr": "sr tablet",
    "sustained release tablet": "sr tablet",
    "sustained release tablets": "sr tablet",
    "er tablet": "er tablet",
    "er tablets": "er tablet",
    "tablet er": "er tablet",
    "extended release tablet": "er tablet",
    "extended release tablets": "er tablet",
    "xr tablet": "xr tablet",
    "xr tablets": "xr tablet",
    "tablet xr": "xr tablet",
    "pr tablet": "pr tablet",
    "pr tablets": "pr tablet",
    "tablet pr": "pr tablet",
    "cr tablet": "cr tablet",
    "cr tablets": "cr tablet",
    "tablet cr": "cr tablet",
    "controlled release tablet": "cr tablet",
    "controlled release tablets": "cr tablet",
    "mr tablet": "mr tablet",
    "mr tablets": "mr tablet",
    "tablet mr": "mr tablet",
    "modified release tablet": "mr tablet",
    "modified release tablets": "mr tablet",
    "dr tablet": "dr tablet",
    "dr tablets": "dr tablet",
    "tablet dr": "dr tablet",
    "delayed release tablet": "dr tablet",
    "delayed release tablets": "dr tablet",
    "ec tablet": "ec tablet",
    "ec tablets": "ec tablet",
    "tablet ec": "ec tablet",
    "enteric coated tablet": "ec tablet",
    "enteric coated tablets": "ec tablet",
    "sr capsule": "sr capsule",
    "sr capsules": "sr capsule",
    "capsule sr": "sr capsule",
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


def _clean_salt_component(value: str) -> str:
    """Lowercase, strip punctuation and pharmacopoeia suffixes (IP/BP/USP), collapse spaces."""
    lowered = value.strip().lower()
    no_punct = re.sub(r"[^\w\s]", " ", lowered)
    no_pharm = _PHARMACOPOEIA_RE.sub(" ", no_punct)
    return " ".join(no_pharm.split())


def _get_default_salt_aliases() -> dict[str, str]:
    try:
        raw = load_salt_aliases()
    except Exception:
        return {}
    return {_clean_salt_component(k): _clean_salt_component(v) for k, v in raw.items()}


def _resolve_salt_alias(cleaned_salt: str, alias_map: Mapping[str, str]) -> str:
    return alias_map.get(cleaned_salt, cleaned_salt)


def normalize_salt(salt: str, salt_aliases: Mapping[str, str] | None = None) -> str:
    """Normalize salt string, strip IP/BP/USP and punctuation, and apply explicit aliases."""
    alias_map = (
        {_clean_salt_component(k): _clean_salt_component(v) for k, v in salt_aliases.items()}
        if salt_aliases is not None
        else _get_default_salt_aliases()
    )
    parts: list[str] = []
    for raw_part in salt.split("+"):
        cleaned = _clean_salt_component(raw_part)
        if cleaned:
            parts.append(_resolve_salt_alias(cleaned, alias_map))
    return " + ".join(parts)


def _format_decimal_number(num_str: str) -> str:
    try:
        d = Decimal(num_str).normalize()
        # Avoid scientific notation for integers like 1E+3
        text = format(d, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text
    except InvalidOperation:
        return num_str


def _normalize_single_strength(part: str) -> str:
    cleaned = " ".join(part.strip().lower().split())
    match = _STRENGTH_RE.match(cleaned)
    if not match:
        return re.sub(r"(\d)\s+(mg|mcg|ug|g|gm|ml|iu|%)\b", r"\1\2", cleaned)
    num1, unit1, num2, unit2 = match.groups()
    u1 = _STRENGTH_UNIT_MAP.get(unit1, unit1)
    n1 = _format_decimal_number(num1)
    if num2 is not None and unit2 is not None:
        n2 = _format_decimal_number(num2)
        return f"{n1}{u1}/{n2}{unit2}"
    return f"{n1}{u1}"


def normalize_strength(strength: str) -> str:
    """Normalize strength expressions such as '10 mg' -> '10mg' and '125 mg / 5 ml' -> '125mg/5ml'."""
    parts = [_normalize_single_strength(p) for p in strength.split("+") if p.strip()]
    return " + ".join(parts)


def normalize_form(form: str) -> str:
    """Normalize dosage form labels while keeping special-release and distinct forms separate."""
    no_punct = re.sub(r"[^\w\s]", " ", form.strip().lower())
    collapsed = " ".join(no_punct.split())
    return _FORM_ALIASES.get(collapsed, collapsed)


def _build_composition_key(
    salt: str,
    strength: str,
    alias_map: Mapping[str, str],
) -> tuple[tuple[str, str], ...] | None:
    """Build an order-independent multiset key of (canonical_salt, normalized_strength) pairs."""
    salts = [
        _resolve_salt_alias(_clean_salt_component(part), alias_map)
        for part in salt.split("+")
        if _clean_salt_component(part)
    ]
    strengths = [
        _normalize_single_strength(part)
        for part in strength.split("+")
        if part.strip()
    ]
    if not salts or not strengths or len(salts) != len(strengths):
        return None
    return tuple(sorted(zip(salts, strengths)))


def _extract_numbers(value: str) -> list[str]:
    return _NUM_RE.findall(value)


def _extract_word_tokens(value: str) -> list[str]:
    tokens = _WORD_RE.findall(normalize_text(value))
    return [tok for tok in tokens if tok not in _UNIT_WORDS]


def _word_tokens_match(query_words: list[str], target_text: str) -> bool:
    target_words = _extract_word_tokens(target_text)
    if not query_words:
        return True
    return all(
        any(tw == qw or tw.startswith(qw) for tw in target_words)
        for qw in query_words
    )


def _query_word_matches_target(query_word: str, target_words: Sequence[str]) -> bool:
    """Require exact whole-word matches for short queries (<=3 chars) to prevent unrelated prefix hits."""
    if len(query_word) <= 3:
        return any(tw == query_word for tw in target_words)
    return any(tw == query_word or tw.startswith(query_word) for tw in target_words)


def _score_search_candidate(
    q_norm: str,
    q_words: list[str],
    brand_norm: str,
    brand_words: Sequence[str],
    bs_words: Sequence[str],
    all_words: Sequence[str],
) -> int | None:
    """Rank search match strictly: exact brand -> exact brand words -> prefix/substring -> salt."""
    if not q_words:
        if brand_norm == q_norm:
            return 0
        if brand_norm.startswith(q_norm):
            return 1
        if q_norm in brand_norm:
            return 2
        return 3

    if not all(_query_word_matches_target(qw, all_words) for qw in q_words):
        return None

    in_bs = all(_query_word_matches_target(qw, bs_words) for qw in q_words)
    if brand_norm == q_norm:
        return 0
    if all(any(tw == qw for tw in brand_words) for qw in q_words):
        return 1
    if in_bs and (brand_norm.startswith(q_norm) or q_norm in brand_norm):
        return 2
    if in_bs:
        return 3
    return 4


def _numbers_match(query_numbers: list[str], target_text: str) -> bool:
    if not query_numbers:
        return True
    target_numbers = set(_extract_numbers(target_text))
    return all(num in target_numbers for num in query_numbers)


_SALT_CONDITION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "paracetamol": ("Headache", "Body pain", "Fever"),
    "acetaminophen": ("Headache", "Body pain", "Fever"),
    "ibuprofen": ("Pain", "Swelling", "Fever"),
    "aceclofenac": ("Joint pain", "Body pain", "Swelling"),
    "diclofenac": ("Joint pain", "Muscle pain", "Swelling"),
    "nimesulide": ("Pain", "Fever", "Swelling"),
    "naproxen": ("Joint pain", "Migraine", "Swelling"),
    "etoricoxib": ("Joint pain", "Arthritis", "Swelling"),
    "tramadol": ("Moderate pain", "Body pain"),
    "aspirin": ("Pain", "Fever", "Heart care"),
    "mefenamic acid": ("Period pain", "Body pain", "Fever"),
    "pantoprazole": ("Acidity", "Heartburn", "Gas"),
    "rabeprazole": ("Acidity", "Acid reflux", "Ulcer"),
    "omeprazole": ("Acidity", "Heartburn", "Ulcer"),
    "esomeprazole": ("Acidity", "GERD", "Heartburn"),
    "lansoprazole": ("Acidity", "Ulcer"),
    "ranitidine": ("Acidity", "Heartburn"),
    "famotidine": ("Acidity", "Heartburn"),
    "domperidone": ("Nausea", "Vomiting", "Bloating"),
    "ondansetron": ("Nausea", "Vomiting"),
    "telmisartan": ("High BP", "Hypertension"),
    "amlodipine": ("High BP", "Chest pain"),
    "losartan": ("High BP", "Hypertension"),
    "olmesartan": ("High BP", "Hypertension"),
    "metoprolol": ("High BP", "Heart rate"),
    "atenolol": ("High BP", "Chest pain"),
    "propranolol": ("High BP", "Migraine", "Anxiety"),
    "ramipril": ("High BP", "Heart care"),
    "enalapril": ("High BP", "Heart care"),
    "furosemide": ("Swelling", "High BP"),
    "torasemide": ("Swelling", "High BP"),
    "atorvastatin": ("Cholesterol", "Heart care"),
    "rosuvastatin": ("Cholesterol", "Heart care"),
    "clopidogrel": ("Blood thinner", "Heart care"),
    "metformin": ("Diabetes", "Blood sugar"),
    "metformin hydrochloride": ("Diabetes", "Blood sugar"),
    "glimepiride": ("Diabetes", "Blood sugar"),
    "gliclazide": ("Diabetes", "Blood sugar"),
    "sitagliptin": ("Diabetes", "Blood sugar"),
    "vildagliptin": ("Diabetes", "Blood sugar"),
    "teneligliptin": ("Diabetes", "Blood sugar"),
    "dapagliflozin": ("Diabetes", "Blood sugar"),
    "empagliflozin": ("Diabetes", "Blood sugar"),
    "amoxycillin": ("Bacterial infection", "Throat", "Ear"),
    "clavulanic acid": ("Bacterial infection",),
    "azithromycin": ("Bacterial infection", "Throat", "Chest"),
    "cefixime": ("Bacterial infection", "UTI", "Throat"),
    "cefpodoxime": ("Bacterial infection", "Respiratory"),
    "cefuroxime": ("Bacterial infection", "Sinus", "Chest"),
    "ceftriaxone": ("Bacterial infection",),
    "ciprofloxacin": ("Bacterial infection", "UTI"),
    "ofloxacin": ("Bacterial infection", "Stomach", "UTI"),
    "levofloxacin": ("Bacterial infection", "Chest", "Sinus"),
    "ornidazole": ("Stomach infection", "Diarrhea"),
    "metronidazole": ("Stomach infection", "Dental"),
    "doxycycline": ("Bacterial infection", "Acne"),
    "albendazole": ("Worm infection",),
    "ivermectin": ("Parasite infection",),
    "fluconazole": ("Fungal infection",),
    "itraconazole": ("Fungal infection",),
    "cetirizine": ("Allergy", "Sneezing", "Cold"),
    "levocetirizine": ("Allergy", "Sneezing", "Itching"),
    "fexofenadine": ("Allergy", "Sneezing", "Hives"),
    "loratadine": ("Allergy", "Sneezing"),
    "montelukast": ("Asthma", "Allergy", "Breathing"),
    "chlorpheniramine": ("Cold", "Sneezing", "Allergy"),
    "phenylephrine": ("Blocked nose", "Cold"),
    "ambroxol": ("Wet cough", "Mucus"),
    "bromhexine": ("Wet cough", "Mucus"),
    "dextromethorphan": ("Dry cough",),
    "guaifenesin": ("Chest congestion", "Mucus"),
    "salbutamol": ("Asthma", "Breathing"),
    "levosalbutamol": ("Asthma", "Breathing"),
    "terbutaline": ("Asthma", "Breathing"),
    "budesonide": ("Asthma", "Allergy"),
    "thyroxine": ("Thyroid",),
    "levothyroxine": ("Thyroid",),
    "pregabalin": ("Nerve pain",),
    "gabapentin": ("Nerve pain",),
    "methylcobalamin": ("Nerve health", "Vitamin B12"),
    "sertraline": ("Depression", "Anxiety"),
    "escitalopram": ("Depression", "Anxiety"),
    "alprazolam": ("Anxiety", "Sleep"),
    "clonazepam": ("Anxiety", "Seizures"),
    "betahistine": ("Vertigo", "Dizziness"),
    "sildenafil": ("Erectile dysfunction",),
    "tadalafil": ("Erectile dysfunction",),
    "finasteride": ("Hair loss", "Prostate"),
    "tamsulosin": ("Prostate", "Urinary flow"),
    "ursodeoxycholic acid": ("Liver care", "Gallstones"),
    "calcium": ("Bone strength", "Calcium"),
    "vitamin d3": ("Bone strength", "Vitamin D"),
    "cholecalciferol": ("Bone strength", "Vitamin D"),
    "folic acid": ("Anemia", "Nutrition"),
    "ferrous ascorbate": ("Anemia", "Iron"),
    "caffeine": ("Headache", "Alertness"),
    "drotaverine": ("Stomach cramps", "Spasm"),
    "hyoscine": ("Stomach cramps",),
    "loperamide": ("Diarrhea",),
    "prednisolone": ("Inflammation", "Allergy"),
    "deflazacort": ("Inflammation", "Allergy"),
    "hydroxyzine": ("Itching", "Allergy", "Anxiety"),
    "trypsin": ("Swelling", "Wound healing"),
    "chymotrypsin": ("Swelling", "Wound healing"),
    "serratiopeptidase": ("Swelling", "Pain"),
}


def get_condition_keywords(salt: str) -> list[str]:
    """Return short condition keywords for a medicine salt or combination salt."""
    norm = normalize_salt(salt)
    if not norm:
        return []
    keywords: list[str] = []
    seen: set[str] = set()
    for part in norm.split("+"):
        token = part.strip()
        if not token:
            continue
        matched = _SALT_CONDITION_KEYWORDS.get(token)
        if matched is None:
            for key, vals in _SALT_CONDITION_KEYWORDS.items():
                if key in token:
                    matched = vals
                    break
        if matched:
            for kw in matched:
                if kw not in seen:
                    seen.add(kw)
                    keywords.append(kw)
                    if len(keywords) >= 4:
                        return keywords
    return keywords


def candidate_to_dict(record: BrandRecord) -> dict[str, Any]:
    """Serialize a BrandRecord into the API candidate shape."""
    return {
        "id": record.id,
        "brand": record.brand,
        "salt": record.salt,
        "strength": record.strength,
        "form": record.form,
        "conditions": get_condition_keywords(record.salt),
    }


@dataclass
class _BrandCatalogIndex:
    entries: list[tuple[BrandRecord, str, tuple[str, ...], tuple[str, ...], frozenset[str]]]
    id_map: dict[str, BrandRecord]
    prefix_all: dict[str, list[int]]
    prefix_brand: dict[str, list[int]]
    num_bs: dict[str, list[int]]


_CATALOG_INDEX_CACHE: dict[tuple[int, str, str, str], _BrandCatalogIndex] = {}


def _append_unique_sorted(bucket_map: dict[str, list[int]], key: str, idx: int) -> None:
    lst = bucket_map.get(key)
    if lst is None:
        bucket_map[key] = [idx]
    elif lst[-1] != idx:
        lst.append(idx)


def _get_brand_index(brands: list[BrandRecord]) -> _BrandCatalogIndex | None:
    n = len(brands)
    if n <= 100:
        return None
    key = (n, brands[0].id, brands[n // 2].id, brands[-1].id)
    cached = _CATALOG_INDEX_CACHE.get(key)
    if cached is not None:
        return cached

    entries: list[tuple[BrandRecord, str, tuple[str, ...], tuple[str, ...], frozenset[str]]] = []
    id_map: dict[str, BrandRecord] = {}
    prefix_all: dict[str, list[int]] = {}
    prefix_brand: dict[str, list[int]] = {}
    num_bs: dict[str, list[int]] = {}
    unit_words = _UNIT_WORDS
    word_re = _WORD_RE
    num_re = _NUM_RE

    for idx, record in enumerate(brands):
        brand_low = " ".join(record.brand.lower().split())
        salt_low = record.salt.lower()
        strength_low = record.strength.lower()

        raw_brand_words = tuple(w for w in word_re.findall(brand_low) if w not in unit_words)
        raw_strength_words = [w for w in word_re.findall(strength_low) if w not in unit_words]
        raw_salt_words = [w for w in word_re.findall(salt_low) if w not in unit_words]

        bs_words = raw_brand_words + tuple(raw_strength_words)
        all_words = bs_words + tuple(raw_salt_words)

        bs_nums_list = num_re.findall(f"{brand_low} {strength_low}")
        bs_nums = frozenset(bs_nums_list)

        entries.append((record, brand_low, bs_words, all_words, bs_nums))
        id_map[record.id] = record

        for w in raw_brand_words:
            wlen = len(w)
            if wlen >= 2:
                for plen in (2, 3, 4):
                    if wlen >= plen:
                        _append_unique_sorted(prefix_brand, w[:plen], idx)

        for w in all_words:
            wlen = len(w)
            if wlen >= 2:
                for plen in (2, 3, 4):
                    if wlen >= plen:
                        _append_unique_sorted(prefix_all, w[:plen], idx)

        for num in bs_nums:
            _append_unique_sorted(num_bs, num, idx)

    index = _BrandCatalogIndex(
        entries=entries,
        id_map=id_map,
        prefix_all=prefix_all,
        prefix_brand=prefix_brand,
        num_bs=num_bs,
    )
    _CATALOG_INDEX_CACHE.clear()
    _CATALOG_INDEX_CACHE[key] = index
    return index


def warm_brand_index(brands: list[BrandRecord]) -> None:
    """Pre-build the in-memory brand search index at startup."""
    _get_brand_index(brands)


def _intersect_buckets(buckets: list[list[int]]) -> set[int]:
    buckets.sort(key=len)
    common = set(buckets[0])
    for b in buckets[1:]:
        common.intersection_update(b)
        if not common:
            break
    return common


def _search_brands_indexed(
    q_norm: str,
    q_words: list[str],
    q_numbers: list[str],
    index: _BrandCatalogIndex,
    limit: int,
) -> list[BrandRecord]:
    buckets: list[list[int]] = []
    for num in q_numbers:
        bucket = index.num_bs.get(num)
        if not bucket:
            return []
        buckets.append(bucket)
    for qw in q_words:
        if len(qw) >= 2:
            bucket = index.prefix_all.get(qw[: min(4, len(qw))])
            if not bucket:
                return []
            buckets.append(bucket)

    candidate_indices: Any = (
        _intersect_buckets(buckets) if buckets else range(len(index.entries))
    )
    if not candidate_indices:
        return []

    scored: list[tuple[int, str, BrandRecord]] = []
    for idx in candidate_indices:
        record, brand_norm, bs_words, all_words, bs_nums = index.entries[idx]
        if q_numbers and not all(num in bs_nums for num in q_numbers):
            continue

        brand_words = _extract_word_tokens(brand_norm)
        rank = _score_search_candidate(q_norm, q_words, brand_norm, brand_words, bs_words, all_words)
        if rank is None:
            continue
        scored.append((rank, brand_norm, record))

    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored[:limit]]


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

    index = _get_brand_index(brands)
    if index is not None:
        return _search_brands_indexed(q_norm, q_words, q_numbers, index, limit)

    scored: list[tuple[int, str, BrandRecord]] = []
    for record in brands:
        brand_norm = normalize_text(record.brand)
        salt_norm = normalize_salt(record.salt)
        strength_norm = normalize_strength(record.strength)
        brand_and_strength = f"{brand_norm} {strength_norm}"
        all_fields = f"{brand_norm} {salt_norm} {strength_norm}"

        if not _numbers_match(q_numbers, brand_and_strength):
            continue

        brand_words = _extract_word_tokens(brand_norm)
        bs_words = _extract_word_tokens(brand_and_strength)
        all_words = _extract_word_tokens(all_fields)
        rank = _score_search_candidate(q_norm, q_words, brand_norm, brand_words, bs_words, all_words)
        if rank is None:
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

    # Handle bare numeric strength on box/strip (e.g. "40" from "TELMIKIND - 40" -> "40mg")
    if re.fullmatch(r"\d+(?:\.\d+)?", scanned_norm) and "+" not in record.strength:
        record_nums = _extract_numbers(record_strength_norm)
        if len(record_nums) == 1 and scanned_norm == record_nums[0]:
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

    index = _get_brand_index(brands)
    if index is not None:
        buckets: list[list[int]] = []
        for bw in brand_words:
            if len(bw) >= 2:
                bucket = index.prefix_brand.get(bw[: min(4, len(bw))])
                if not bucket:
                    return []
                buckets.append(bucket)
        candidate_indices: Any = (
            _intersect_buckets(buckets) if buckets else range(len(index.entries))
        )
        if not candidate_indices:
            return []

        scored: list[tuple[int, str, BrandRecord]] = []
        for idx in candidate_indices:
            record, record_brand_norm, bs_words, _, _ = index.entries[idx]
            if not _strength_matches_for_scan(strength, record):
                continue
            if not all(
                any(tw == bw or tw.startswith(bw) for tw in bs_words)
                for bw in brand_words
            ):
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

    scored = []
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


def match_generics(
    brand: BrandRecord,
    generics: list[GenericRecord],
    salt_aliases: Mapping[str, str] | None = None,
) -> list[GenericRecord]:
    """Find all Jan Aushadhi generics where normalized (salt, strength) set and form match, cheapest first."""
    alias_map = (
        {_clean_salt_component(k): _clean_salt_component(v) for k, v in salt_aliases.items()}
        if salt_aliases is not None
        else _get_default_salt_aliases()
    )
    target_comp = _build_composition_key(brand.salt, brand.strength, alias_map)
    target_form = normalize_form(brand.form)
    if target_comp is None or not target_form:
        return []

    matches: list[GenericRecord] = []
    for generic in generics:
        gen_comp = _build_composition_key(generic.salt, generic.strength, alias_map)
        if gen_comp == target_comp and normalize_form(generic.form) == target_form:
            matches.append(generic)

    matches.sort(key=lambda g: Decimal(str(g.price)) / Decimal(g.pack_size))
    return matches


def match_generic(
    brand: BrandRecord,
    generics: list[GenericRecord],
    salt_aliases: Mapping[str, str] | None = None,
) -> GenericRecord | None:
    """Find the cheapest exact Jan Aushadhi generic where normalized salt, strength, and form agree."""
    matches = match_generics(brand, generics, salt_aliases=salt_aliases)
    return matches[0] if matches else None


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


def _find_cheaper_same_salt_brands(
    brand: BrandRecord,
    brands: list[BrandRecord],
    limit: int = 3,
) -> list[dict[str, Any]]:
    target_salt = normalize_salt(brand.salt)
    target_strength = normalize_strength(brand.strength)
    target_form = normalize_form(brand.form)
    brand_ppt = _round_currency(Decimal(str(brand.mrp)) / Decimal(brand.pack_size))

    cheaper: list[tuple[Decimal, str, dict[str, Any]]] = []
    for item in brands:
        if item.id == brand.id:
            continue
        if (
            normalize_salt(item.salt) != target_salt
            or normalize_strength(item.strength) != target_strength
            or normalize_form(item.form) != target_form
        ):
            continue
        item_ppt = _round_currency(Decimal(str(item.mrp)) / Decimal(item.pack_size))
        if item_ppt >= brand_ppt:
            continue
        cheaper.append(
            (
                item_ppt,
                item.brand.lower(),
                {
                    "id": item.id,
                    "brand": item.brand,
                    "salt": item.salt,
                    "strength": item.strength,
                    "form": item.form,
                    "price_per_tablet": float(item_ppt),
                },
            )
        )
    cheaper.sort(key=lambda x: (x[0], x[1]))
    return [entry[2] for entry in cheaper[:limit]]


def _build_epharmacy_links(brand: BrandRecord) -> list[dict[str, str]]:
    query = quote_plus(f"{brand.salt} {brand.strength}".strip())
    return [
        {"name": "Tata 1mg", "url": f"https://www.1mg.com/search/all?name={query}"},
        {"name": "Apollo Pharmacy", "url": f"https://www.apollopharmacy.in/search-medicines/{query}"},
    ]


def _not_found_result(
    brand: BrandRecord | None = None,
    brands: list[BrandRecord] | None = None,
) -> dict[str, Any]:
    cheaper_brands = (
        _find_cheaper_same_salt_brands(brand, brands)
        if brand is not None and brands
        else []
    )
    epharmacy_links = _build_epharmacy_links(brand) if brand is not None else []
    return {
        "status": "not_found",
        "verified": True if brand is not None else False,
        "message": None,
        "brand": brand.brand if brand else None,
        "salt": brand.salt if brand else None,
        "strength": brand.strength if brand else None,
        "form": brand.form if brand else None,
        "conditions": get_condition_keywords(brand.salt) if brand else [],
        "cheaper_brands": cheaper_brands,
        "epharmacy_links": epharmacy_links,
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


def _unverified_result(brand: BrandRecord) -> dict[str, Any]:
    """Return a safe response without any generic or savings for unverified brand IDs."""
    return {
        "status": "unverified",
        "verified": False,
        "message": UNVERIFIED_COMPOSITION_TEXT,
        "brand": brand.brand,
        "salt": brand.salt,
        "strength": brand.strength,
        "form": brand.form,
        "conditions": [],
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
    verified_ids: AbstractSet[str] = frozenset(),
) -> dict[str, Any]:
    """Calculate exact per-tablet and monthly savings only for verified brand IDs."""
    index = _get_brand_index(brands)
    if index is not None:
        brand = index.id_map.get(brand_id)
    else:
        brand = next((item for item in brands if item.id == brand_id), None)
    if brand is None:
        return _not_found_result(None)

    matched_generics = match_generics(brand, generics)
    if not matched_generics:
        return _not_found_result(brand, brands)
    generic = matched_generics[0]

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

    generic_name = f"{generic.salt} {generic.strength} {generic.form}"
    matched_ingredient = " ".join(
        _PHARMACOPOEIA_RE.sub(" ", generic.salt).split()
    ) or generic.salt
    matched_via = f"Same active ingredient: {matched_ingredient}, {generic.strength}, {generic.form}"
    generics_payload = [
        {
            "name": f"{g.salt} {g.strength} {g.form}",
            "salt": g.salt,
            "strength": g.strength,
            "form": g.form,
            "pack_size": g.pack_size,
            "price": g.price,
            "price_per_tablet": float(
                _round_currency(Decimal(str(g.price)) / Decimal(g.pack_size))
            ),
        }
        for g in matched_generics
    ]

    return {
        "status": "ok",
        "verified": True,
        "message": None,
        "brand": brand.brand,
        "salt": brand.salt,
        "strength": brand.strength,
        "form": brand.form,
        "generic_id": f"{generic.salt.strip()}|{generic.strength.strip()}|{generic.form.strip()}",
        "generic_name": generic_name,
        "matched_via": matched_via,
        "generics": generics_payload,
        "conditions": get_condition_keywords(brand.salt),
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
    verified_ids: AbstractSet[str] = frozenset(),
) -> dict[str, Any]:
    """Compute itemized and combined monthly savings across verified medicines."""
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
            verified_ids=verified_ids,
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
