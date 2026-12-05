from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

BRANDS_HEADERS = ["id", "brand", "salt", "strength", "form", "pack_size", "mrp"]
GENERICS_HEADERS = ["salt", "strength", "form", "pack_size", "price"]
KENDRAS_HEADERS = ["id", "name", "area", "city", "address", "pincode"]
VERIFIED_BRANDS_HEADERS = ["id"]
SALT_ALIASES_HEADERS = ["canonical_salt", "alias"]

DEFAULT_BRANDS_PATH = Path(__file__).resolve().parent / "brands.csv"
DEFAULT_GENERICS_PATH = Path(__file__).resolve().parent / "generics.csv"
DEFAULT_KENDRAS_PATH = Path(__file__).resolve().parent / "kendras.csv"
DEFAULT_VERIFIED_BRANDS_PATH = Path(__file__).resolve().parent / "verified_brands.csv"
DEFAULT_SALT_ALIASES_PATH = Path(__file__).resolve().parent / "salt_aliases.csv"


class DataValidationError(ValueError):
    """Raised when a CSV data file is missing, malformed, or contains invalid values."""


@dataclass(frozen=True, slots=True)
class BrandRecord:
    id: str
    brand: str
    salt: str
    strength: str
    form: str
    pack_size: int
    mrp: float


@dataclass(frozen=True, slots=True)
class GenericRecord:
    salt: str
    strength: str
    form: str
    pack_size: int
    price: float


@dataclass(frozen=True, slots=True)
class KendraRecord:
    id: str
    name: str
    area: str
    city: str
    address: str
    pincode: str


def _require_non_empty(value: str, field: str, file_name: str, row_num: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise DataValidationError(
            f"{file_name} row {row_num}: '{field}' must not be empty."
        )
    return cleaned


def _parse_positive_int(value: str, field: str, file_name: str, row_num: int) -> int:
    cleaned = _require_non_empty(value, field, file_name, row_num)
    if not (cleaned.isascii() and cleaned.isdigit()):
        raise DataValidationError(
            f"{file_name} row {row_num}: '{field}' must be a positive integer (got {value!r})."
        )
    parsed = int(cleaned)
    if parsed <= 0:
        raise DataValidationError(
            f"{file_name} row {row_num}: '{field}' must be greater than 0 (got {value!r})."
        )
    return parsed


def _parse_positive_float(value: str, field: str, file_name: str, row_num: int) -> float:
    cleaned = _require_non_empty(value, field, file_name, row_num)
    try:
        parsed = float(cleaned)
    except ValueError as exc:
        raise DataValidationError(
            f"{file_name} row {row_num}: '{field}' must be a valid number (got {value!r})."
        ) from exc

    if not math.isfinite(parsed) or parsed <= 0:
        raise DataValidationError(
            f"{file_name} row {row_num}: '{field}' must be a finite number greater than 0 (got {value!r})."
        )
    return parsed


def _read_csv_rows(path: Path, expected_headers: list[str]) -> list[tuple[int, dict[str, str]]]:
    if not path.exists():
        raise DataValidationError(f"CSV file not found: {path}")
    if not path.is_file():
        raise DataValidationError(f"CSV path is not a file: {path}")

    file_name = path.name
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            raw_headers = next(reader)
        except StopIteration as exc:
            raise DataValidationError(f"{file_name}: CSV file is empty; missing headers.") from exc

        headers = [col.strip() for col in raw_headers]
        if headers != expected_headers:
            raise DataValidationError(
                f"{file_name}: invalid headers {headers!r}; expected {expected_headers!r}."
            )

        rows: list[tuple[int, dict[str, str]]] = []
        for row_num, raw_row in enumerate(reader, start=2):
            if len(raw_row) != len(expected_headers):
                raise DataValidationError(
                    f"{file_name} row {row_num}: expected {len(expected_headers)} columns, got {len(raw_row)}."
                )
            rows.append((row_num, dict(zip(expected_headers, raw_row))))
        return rows


@lru_cache(maxsize=8)
def _load_brands_cached(resolved_path: Path, mtime_ns: int, size: int) -> tuple[BrandRecord, ...]:
    file_name = resolved_path.name
    seen_ids: set[str] = set()
    records: list[BrandRecord] = []

    for row_num, row in _read_csv_rows(resolved_path, BRANDS_HEADERS):
        record_id = _require_non_empty(row["id"], "id", file_name, row_num)
        if record_id in seen_ids:
            raise DataValidationError(
                f"{file_name} row {row_num}: duplicate 'id' value {record_id!r}."
            )
        seen_ids.add(record_id)

        records.append(
            BrandRecord(
                id=record_id,
                brand=_require_non_empty(row["brand"], "brand", file_name, row_num),
                salt=_require_non_empty(row["salt"], "salt", file_name, row_num),
                strength=_require_non_empty(row["strength"], "strength", file_name, row_num),
                form=_require_non_empty(row["form"], "form", file_name, row_num),
                pack_size=_parse_positive_int(row["pack_size"], "pack_size", file_name, row_num),
                mrp=_parse_positive_float(row["mrp"], "mrp", file_name, row_num),
            )
        )
    return tuple(records)


def load_brands(path: Path = DEFAULT_BRANDS_PATH) -> list[BrandRecord]:
    """Load and strictly validate branded medicine rows from brands.csv."""
    if not path.exists():
        raise DataValidationError(f"CSV file not found: {path}")
    if not path.is_file():
        raise DataValidationError(f"CSV path is not a file: {path}")
    stat = path.stat()
    return list(_load_brands_cached(path.resolve(), stat.st_mtime_ns, stat.st_size))


def load_generics(path: Path = DEFAULT_GENERICS_PATH) -> list[GenericRecord]:
    """Load and strictly validate Jan Aushadhi generic rows from generics.csv."""
    file_name = path.name
    records: list[GenericRecord] = []

    for row_num, row in _read_csv_rows(path, GENERICS_HEADERS):
        records.append(
            GenericRecord(
                salt=_require_non_empty(row["salt"], "salt", file_name, row_num),
                strength=_require_non_empty(row["strength"], "strength", file_name, row_num),
                form=_require_non_empty(row["form"], "form", file_name, row_num),
                pack_size=_parse_positive_int(row["pack_size"], "pack_size", file_name, row_num),
                price=_parse_positive_float(row["price"], "price", file_name, row_num),
            )
        )
    return records


def load_kendras(path: Path = DEFAULT_KENDRAS_PATH) -> list[KendraRecord]:
    """Load and validate Jan Aushadhi Kendra locations from kendras.csv."""
    file_name = path.name
    seen_ids: set[str] = set()
    records: list[KendraRecord] = []

    for row_num, row in _read_csv_rows(path, KENDRAS_HEADERS):
        record_id = _require_non_empty(row["id"], "id", file_name, row_num)
        if record_id in seen_ids:
            raise DataValidationError(
                f"{file_name} row {row_num}: duplicate 'id' value {record_id!r}."
            )
        seen_ids.add(record_id)

        pincode = _require_non_empty(row["pincode"], "pincode", file_name, row_num)
        if not (pincode.isascii() and pincode.isdigit() and len(pincode) == 6):
            raise DataValidationError(
                f"{file_name} row {row_num}: 'pincode' must be a 6-digit Indian PIN code (got {row['pincode']!r})."
            )

        records.append(
            KendraRecord(
                id=record_id,
                name=_require_non_empty(row["name"], "name", file_name, row_num),
                area=_require_non_empty(row["area"], "area", file_name, row_num),
                city=_require_non_empty(row["city"], "city", file_name, row_num),
                address=_require_non_empty(row["address"], "address", file_name, row_num),
                pincode=pincode,
            )
        )
    return records


@lru_cache(maxsize=8)
def _load_verified_brand_ids_cached(
    resolved_path: Path, mtime_ns: int, size: int
) -> frozenset[str]:
    file_name = resolved_path.name
    verified: set[str] = set()
    for row_num, row in _read_csv_rows(resolved_path, VERIFIED_BRANDS_HEADERS):
        verified.add(_require_non_empty(row["id"], "id", file_name, row_num))
    return frozenset(verified)


def load_verified_brand_ids(
    path: Path = DEFAULT_VERIFIED_BRANDS_PATH,
) -> frozenset[str]:
    """Load strictly verified brand IDs from verified_brands.csv."""
    if not path.exists():
        raise DataValidationError(f"CSV file not found: {path}")
    if not path.is_file():
        raise DataValidationError(f"CSV path is not a file: {path}")
    stat = path.stat()
    return _load_verified_brand_ids_cached(path.resolve(), stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=8)
def _load_salt_aliases_cached(
    resolved_path: Path, mtime_ns: int, size: int
) -> tuple[tuple[str, str], ...]:
    file_name = resolved_path.name
    seen_aliases: dict[str, str] = {}
    pairs: list[tuple[str, str]] = []

    for row_num, row in _read_csv_rows(resolved_path, SALT_ALIASES_HEADERS):
        canonical = _require_non_empty(row["canonical_salt"], "canonical_salt", file_name, row_num)
        alias = _require_non_empty(row["alias"], "alias", file_name, row_num)
        alias_key = alias.lower()
        canonical_val = canonical.lower()
        existing = seen_aliases.get(alias_key)
        if existing is not None and existing != canonical_val:
            raise DataValidationError(
                f"{file_name} row {row_num}: conflicting canonical_salt for alias {alias!r}."
            )
        seen_aliases[alias_key] = canonical_val
        pairs.append((alias_key, canonical_val))

    return tuple(pairs)


def load_salt_aliases(
    path: Path = DEFAULT_SALT_ALIASES_PATH,
) -> dict[str, str]:
    """Load strictly validated salt alias mappings (alias -> canonical_salt)."""
    if not path.exists():
        raise DataValidationError(f"CSV file not found: {path}")
    if not path.is_file():
        raise DataValidationError(f"CSV path is not a file: {path}")
    stat = path.stat()
    return dict(_load_salt_aliases_cached(path.resolve(), stat.st_mtime_ns, stat.st_size))
