"""Read-only audit script to flag brand rows with two+ strengths in the name but only one salt.

Note: This script never modifies any CSV file and does not catch combination brands whose
names omit the second strength (e.g. "Telma H Tablet").
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from data_loader import BrandRecord, DEFAULT_BRANDS_PATH, load_brands

_VOLUME_DENOM_RE = re.compile(r"/\s*\d*(?:\.\d+)?\s*ml\b", re.I)
_SLASH_TWO_NUMS_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|gm|iu|%)?\s*/\s*\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|gm|iu|%)?\b",
    re.I,
)
_EXPLICIT_STRENGTH_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|iu|%)\b", re.I)


@dataclass(frozen=True)
class SuspiciousBrand:
    id: str
    brand: str
    salt: str
    strength: str
    form: str


def is_suspicious_single_salt_brand(record: BrandRecord) -> bool:
    """Return True when the brand name indicates 2+ strengths while salt lists only one."""
    salt_parts = [part.strip() for part in record.salt.split("+") if part.strip()]
    if len(salt_parts) != 1:
        return False

    cleaned_name = _VOLUME_DENOM_RE.sub("", record.brand)
    if _SLASH_TWO_NUMS_RE.search(cleaned_name):
        return True
    if len(_EXPLICIT_STRENGTH_RE.findall(cleaned_name)) >= 2:
        return True
    return False


def find_suspicious_brands(brands_path: Path = DEFAULT_BRANDS_PATH) -> list[SuspiciousBrand]:
    """Scan brands.csv read-only and return rows needing manual composition review."""
    brands = load_brands(brands_path)
    return [
        SuspiciousBrand(
            id=rec.id,
            brand=rec.brand,
            salt=rec.salt,
            strength=rec.strength,
            form=rec.form,
        )
        for rec in brands
        if is_suspicious_single_salt_brand(rec)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="List brands with 2+ strengths in the name but only 1 salt (read-only)."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_BRANDS_PATH,
        help="Path to brands.csv (defaults to backend/brands.csv)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional max rows to print (0 = print all)",
    )
    args = parser.parse_args()

    flagged = find_suspicious_brands(args.csv)
    print(f"Found {len(flagged)} suspicious rows in {args.csv} (read-only audit):")
    rows_to_print = flagged[: args.limit] if args.limit > 0 else flagged
    for item in rows_to_print:
        print(f"{item.id}\t{item.brand}\t{item.salt}\t{item.strength}\t{item.form}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
