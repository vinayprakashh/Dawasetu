from __future__ import annotations

import csv
import hashlib
import os
import sqlite3
import tempfile
from pathlib import Path

from data_loader import (
    BRANDS_HEADERS,
    DEFAULT_BRANDS_PATH,
    BrandRecord,
    DataValidationError,
    _parse_positive_float,
    _parse_positive_int,
    _require_non_empty,
)
from matcher import (
    _extract_numbers,
    _extract_word_tokens,
    match_scan_candidates,
    normalize_text,
    search_brands,
)

DEFAULT_INDEX_DB_PATH = Path(__file__).resolve().parent / ".catalog_cache.sqlite"


def _db_path_for_csv(brands_path: Path) -> Path:
    resolved = brands_path.resolve()
    if resolved == DEFAULT_BRANDS_PATH.resolve():
        return DEFAULT_INDEX_DB_PATH
    digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"dawasetu_brands_{digest}.sqlite"


def _row_to_brand(row: tuple[object, ...]) -> BrandRecord:
    return BrandRecord(
        id=str(row[0]),
        brand=str(row[1]),
        salt=str(row[2]),
        strength=str(row[3]),
        form=str(row[4]),
        pack_size=int(row[5]),  # type: ignore[arg-type]
        mrp=float(row[6]),  # type: ignore[arg-type]
    )


def _is_index_fresh(db_path: Path, mtime_ns: int, size: int) -> bool:
    if not db_path.is_file():
        return False
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return False
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT mtime_ns, size FROM cache_meta WHERE id = 1"
        ).fetchone()
        return row is not None and int(row[0]) == mtime_ns and int(row[1]) == size
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def _build_sqlite_index(csv_path: Path, db_path: Path, mtime_ns: int, size: int) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_name(f"{db_path.name}.{os.getpid()}.tmp")
    if tmp_path.exists():
        tmp_path.unlink(missing_ok=True)

    file_name = csv_path.name
    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute("PRAGMA journal_mode = OFF")
        conn.execute("PRAGMA synchronous = OFF")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute(
            """
            CREATE TABLE cache_meta (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                mtime_ns INTEGER NOT NULL,
                size INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE brands (
                rowid INTEGER PRIMARY KEY AUTOINCREMENT,
                id TEXT UNIQUE NOT NULL,
                brand TEXT NOT NULL,
                brand_low TEXT NOT NULL,
                salt TEXT NOT NULL,
                strength TEXT NOT NULL,
                form TEXT NOT NULL,
                pack_size INTEGER NOT NULL,
                mrp REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE VIRTUAL TABLE brands_fts USING fts5(
                brand,
                salt,
                strength,
                prefix='2 3 4',
                tokenize='unicode61',
                content='brands',
                content_rowid='rowid'
            )
            """
        )

        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            try:
                raw_headers = next(reader)
            except StopIteration as exc:
                raise DataValidationError(
                    f"{file_name}: CSV file is empty; missing headers."
                ) from exc

            headers = [col.strip() for col in raw_headers]
            if headers != BRANDS_HEADERS:
                raise DataValidationError(
                    f"{file_name}: invalid headers {headers!r}; expected {BRANDS_HEADERS!r}."
                )

            seen_ids: set[str] = set()
            batch: list[tuple[str, str, str, str, str, str, int, float]] = []
            insert_sql = (
                "INSERT INTO brands (id, brand, brand_low, salt, strength, form, pack_size, mrp) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            )

            for row_num, raw_row in enumerate(reader, start=2):
                if len(raw_row) != len(BRANDS_HEADERS):
                    raise DataValidationError(
                        f"{file_name} row {row_num}: expected {len(BRANDS_HEADERS)} columns, got {len(raw_row)}."
                    )
                row = dict(zip(BRANDS_HEADERS, raw_row))
                record_id = _require_non_empty(row["id"], "id", file_name, row_num)
                if record_id in seen_ids:
                    raise DataValidationError(
                        f"{file_name} row {row_num}: duplicate 'id' value {record_id!r}."
                    )
                seen_ids.add(record_id)

                brand = _require_non_empty(row["brand"], "brand", file_name, row_num)
                salt = _require_non_empty(row["salt"], "salt", file_name, row_num)
                strength = _require_non_empty(row["strength"], "strength", file_name, row_num)
                form = _require_non_empty(row["form"], "form", file_name, row_num)
                pack_size = _parse_positive_int(row["pack_size"], "pack_size", file_name, row_num)
                mrp = _parse_positive_float(row["mrp"], "mrp", file_name, row_num)
                brand_low = " ".join(brand.lower().split())
                batch.append((record_id, brand, brand_low, salt, strength, form, pack_size, mrp))

                if len(batch) >= 10_000:
                    conn.executemany(insert_sql, batch)
                    batch.clear()

            if batch:
                conn.executemany(insert_sql, batch)
                batch.clear()

        conn.execute("CREATE INDEX idx_brands_low ON brands(brand_low)")
        conn.execute("INSERT INTO brands_fts(brands_fts) VALUES('rebuild')")
        conn.execute("INSERT INTO cache_meta (id, mtime_ns, size) VALUES (1, ?, ?)", (mtime_ns, size))
        conn.commit()
    except Exception:
        conn.close()
        tmp_path.unlink(missing_ok=True)
        raise
    else:
        conn.close()
        tmp_path.replace(db_path)


def ensure_brand_index(brands_path: Path = DEFAULT_BRANDS_PATH) -> Path:
    """Ensure the SQLite FTS5 index derived strictly from brands.csv is up to date."""
    if not brands_path.exists():
        raise DataValidationError(f"CSV file not found: {brands_path}")
    if not brands_path.is_file():
        raise DataValidationError(f"CSV path is not a file: {brands_path}")

    resolved = brands_path.resolve()
    stat = resolved.stat()
    db_path = _db_path_for_csv(resolved)
    if not _is_index_fresh(db_path, stat.st_mtime_ns, stat.st_size):
        _build_sqlite_index(resolved, db_path, stat.st_mtime_ns, stat.st_size)
    return db_path


def _open_readonly(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)


def _fts_query_from_tokens(
    tokens: list[str],
    column: str | None = None,
    prefix: bool = True,
) -> str:
    clauses: list[str] = []
    for raw in tokens:
        cleaned = "".join(ch for ch in raw if ch.isalnum())
        if len(cleaned) >= 2:
            term = f'"{cleaned}"*' if prefix else f'"{cleaned}"'
            clauses.append(f"{column} : {term}" if column else term)
    return " AND ".join(clauses)


def search_brands_indexed(
    query: str,
    brands_path: Path = DEFAULT_BRANDS_PATH,
    limit: int = 3,
) -> list[BrandRecord]:
    """Search branded medicines via the disk-backed SQLite FTS5 cache and exact matcher ranking."""
    q_norm = normalize_text(query)
    if not q_norm:
        return []

    q_words = _extract_word_tokens(q_norm)
    q_numbers = _extract_numbers(q_norm)
    if not q_words and not q_numbers:
        return []

    db_path = ensure_brand_index(brands_path)
    candidates_by_id: dict[str, BrandRecord] = {}
    conn = _open_readonly(db_path)
    try:
        cur = conn.cursor()
        # 1. Exact & prefix B-tree scan on normalized lowercase brand name
        prefix_upper = f"{q_norm}\uffff"
        for row in cur.execute(
            """
            SELECT id, brand, salt, strength, form, pack_size, mrp
            FROM brands
            WHERE brand_low >= ? AND brand_low < ?
            ORDER BY length(brand_low) ASC, brand_low ASC
            LIMIT 100
            """,
            (q_norm, prefix_upper),
        ):
            rec = _row_to_brand(row)
            candidates_by_id[rec.id] = rec

        # 2. Exact-token FTS5 query first so short whole words are not crowded out by prefix hits
        fts_tokens = [w for w in q_words if len(w) >= 2] + [n for n in q_numbers if len(n) >= 2]
        exact_fts_query = _fts_query_from_tokens(fts_tokens, prefix=False)
        if exact_fts_query:
            for row in cur.execute(
                """
                SELECT b.id, b.brand, b.salt, b.strength, b.form, b.pack_size, b.mrp
                FROM brands_fts
                JOIN brands b ON b.rowid = brands_fts.rowid
                WHERE brands_fts MATCH ?
                ORDER BY bm25(brands_fts, 10.0, 2.0, 5.0), length(b.brand_low) ASC
                LIMIT 300
                """,
                (exact_fts_query,),
            ):
                rec = _row_to_brand(row)
                candidates_by_id[rec.id] = rec

        # 3. FTS5 word/number prefix query when at least one word allows prefix matching (>=4 chars)
        if any(len(w) >= 4 for w in q_words) or (not q_words and q_numbers):
            fts_query = _fts_query_from_tokens(fts_tokens, prefix=True)
            if fts_query:
                for row in cur.execute(
                    """
                    SELECT b.id, b.brand, b.salt, b.strength, b.form, b.pack_size, b.mrp
                    FROM brands_fts
                    JOIN brands b ON b.rowid = brands_fts.rowid
                    WHERE brands_fts MATCH ?
                    ORDER BY bm25(brands_fts, 10.0, 2.0, 5.0), length(b.brand_low) ASC
                    LIMIT 800
                    """,
                    (fts_query,),
                ):
                    rec = _row_to_brand(row)
                    candidates_by_id[rec.id] = rec

        # 4. Mid-word substring fallback only for longer queries (>=4 chars)
        if len(candidates_by_id) < limit and len(q_norm) >= 4:
            like_pattern = f"%{q_norm}%"
            for row in cur.execute(
                """
                SELECT id, brand, salt, strength, form, pack_size, mrp
                FROM brands
                WHERE brand_low LIKE ? OR lower(salt) LIKE ?
                ORDER BY length(brand_low) ASC, brand_low ASC
                LIMIT 300
                """,
                (like_pattern, like_pattern),
            ):
                rec = _row_to_brand(row)
                candidates_by_id[rec.id] = rec
    finally:
        conn.close()

    return search_brands(query, list(candidates_by_id.values()), limit=limit)


def match_scan_candidates_indexed(
    brand: str | None,
    strength: str | None,
    brands_path: Path = DEFAULT_BRANDS_PATH,
    limit: int = 3,
) -> list[BrandRecord]:
    """Match scanned brand & strength strictly via SQLite candidate narrowing + exact matcher."""
    if not brand or not strength:
        return []

    brand_norm = normalize_text(brand)
    brand_words = _extract_word_tokens(brand_norm)
    if not brand_words:
        return []

    db_path = ensure_brand_index(brands_path)
    candidates_by_id: dict[str, BrandRecord] = {}
    conn = _open_readonly(db_path)
    try:
        cur = conn.cursor()
        prefix_upper = f"{brand_norm}\uffff"
        for row in cur.execute(
            """
            SELECT id, brand, salt, strength, form, pack_size, mrp
            FROM brands
            WHERE brand_low >= ? AND brand_low < ?
            ORDER BY length(brand_low) ASC, brand_low ASC
            LIMIT 100
            """,
            (brand_norm, prefix_upper),
        ):
            rec = _row_to_brand(row)
            candidates_by_id[rec.id] = rec

        fts_query = _fts_query_from_tokens(brand_words, column="brand")
        if fts_query:
            for row in cur.execute(
                """
                SELECT b.id, b.brand, b.salt, b.strength, b.form, b.pack_size, b.mrp
                FROM brands_fts
                JOIN brands b ON b.rowid = brands_fts.rowid
                WHERE brands_fts MATCH ?
                ORDER BY bm25(brands_fts, 10.0, 2.0, 5.0), length(b.brand_low) ASC
                LIMIT 600
                """,
                (fts_query,),
            ):
                rec = _row_to_brand(row)
                candidates_by_id[rec.id] = rec

        if not candidates_by_id:
            like_pattern = f"%{brand_norm}%"
            for row in cur.execute(
                """
                SELECT id, brand, salt, strength, form, pack_size, mrp
                FROM brands
                WHERE brand_low LIKE ?
                ORDER BY length(brand_low) ASC, brand_low ASC
                LIMIT 300
                """,
                (like_pattern,),
            ):
                rec = _row_to_brand(row)
                candidates_by_id[rec.id] = rec
    finally:
        conn.close()

    return match_scan_candidates(
        brand=brand,
        strength=strength,
        brands=list(candidates_by_id.values()),
        limit=limit,
    )


def get_brand_by_id(brand_id: str, brands_path: Path = DEFAULT_BRANDS_PATH) -> list[BrandRecord]:
    """Fetch a single confirmed BrandRecord by exact ID from the SQLite index."""
    db_path = ensure_brand_index(brands_path)
    conn = _open_readonly(db_path)
    try:
        row = conn.execute(
            "SELECT id, brand, salt, strength, form, pack_size, mrp FROM brands WHERE id = ?",
            (brand_id,),
        ).fetchone()
        return [_row_to_brand(row)] if row else []
    finally:
        conn.close()


def get_brands_by_ids(
    brand_ids: list[str], brands_path: Path = DEFAULT_BRANDS_PATH
) -> list[BrandRecord]:
    """Fetch confirmed BrandRecords matching any of the given IDs."""
    unique_ids = list(dict.fromkeys(bid for bid in brand_ids if bid))
    if not unique_ids:
        return []
    db_path = ensure_brand_index(brands_path)
    conn = _open_readonly(db_path)
    try:
        placeholders = ",".join("?" for _ in unique_ids)
        rows = conn.execute(
            f"SELECT id, brand, salt, strength, form, pack_size, mrp FROM brands WHERE id IN ({placeholders})",
            unique_ids,
        ).fetchall()
        return [_row_to_brand(r) for r in rows]
    finally:
        conn.close()
