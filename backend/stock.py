from __future__ import annotations

import math
import os
import random
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from config import get_settings
from catalog_index import ensure_brand_index
from data_loader import DEFAULT_GENERICS_PATH, DEFAULT_KENDRAS_PATH, load_generics, load_kendras

DEFAULT_STOCK_DB_PATH = Path(__file__).resolve().parent / "stock.db"


def _admin_pin() -> str:
    return os.getenv("KENDRA_ADMIN_PIN", "1234").strip() or "1234"

_BENGALURU_CENTER = (12.9716, 77.5946)
_AREA_COORDS: dict[str, tuple[float, float]] = {
    "basavanagudi": (12.9406, 77.5738),
    "jayanagar": (12.9308, 77.5838),
    "btm layout": (12.9166, 77.6101),
    "marathahalli": (12.9591, 77.6974),
    "begur road": (12.8825, 77.6244),
    "mallathahalli": (12.9612, 77.5015),
    "yelahanka": (13.1007, 77.5963),
}

router = APIRouter()


def generic_id_for(salt: str, strength: str, form: str) -> str:
    return f"{salt.strip()}|{strength.strip()}|{form.strip()}"


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def _kendra_coords(kendra: Any) -> tuple[float, float, bool]:
    lat = getattr(kendra, "lat", None)
    lng = getattr(kendra, "lng", None)
    if lat is not None and lng is not None:
        return float(lat), float(lng), False
    coords = _AREA_COORDS.get(kendra.area.strip().lower(), _BENGALURU_CENTER)
    return coords[0], coords[1], True


def _connect(db_path: Path = DEFAULT_STOCK_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_stock_db(
    db_path: Path = DEFAULT_STOCK_DB_PATH,
    kendras_path: Path | None = None,
    generics_path: Path | None = None,
) -> None:
    """Create stock & orders tables and seed every kendra x generic with qty 0-20 on first run."""
    settings = get_settings()
    k_path = kendras_path or settings.kendras_path or DEFAULT_KENDRAS_PATH
    g_path = generics_path or settings.generics_path or DEFAULT_GENERICS_PATH

    conn = _connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stock (
                kendra_id TEXT NOT NULL,
                generic_id TEXT NOT NULL,
                qty INTEGER NOT NULL,
                updated_at REAL NOT NULL,
                PRIMARY KEY (kendra_id, generic_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                kendra_id TEXT NOT NULL,
                generic_id TEXT NOT NULL,
                qty INTEGER NOT NULL,
                otp TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at REAL NOT NULL,
                eta_min INTEGER NOT NULL
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM stock").fetchone()[0]
        if count == 0:
            kendras = load_kendras(k_path)
            generics = load_generics(g_path)
            now = time.time()
            rows = [
                (k.id, generic_id_for(g.salt, g.strength, g.form), random.randint(0, 20), now)
                for k in kendras
                for g in generics
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO stock (kendra_id, generic_id, qty, updated_at) VALUES (?, ?, ?, ?)",
                rows,
            )
        conn.commit()
    finally:
        conn.close()


def _ensure_db() -> Path:
    db_path = DEFAULT_STOCK_DB_PATH
    if not db_path.exists():
        init_stock_db(db_path)
    return db_path


def compute_order_status(elapsed_seconds: float) -> str:
    """Replaceable mock delivery progression based on elapsed seconds since order creation."""
    if elapsed_seconds >= 35:
        return "delivered"
    if elapsed_seconds >= 22:
        return "picked_up"
    if elapsed_seconds >= 12:
        return "rider_assigned"
    if elapsed_seconds >= 5:
        return "accepted"
    return "placed"


class StockUpdateRequest(BaseModel):
    generic_id: str = Field(..., min_length=1)
    qty: int = Field(..., ge=0, le=10000)


class CreateOrderRequest(BaseModel):
    kendra_id: str = Field(..., min_length=1)
    generic_id: str = Field(..., min_length=1)
    qty: int = Field(..., ge=1, le=100)
    lat: float | None = None
    lng: float | None = None


@router.get("/kendras/stock")
def get_kendras_stock(
    generic_id: str = Query(..., min_length=1),
    lat: float = Query(_BENGALURU_CENTER[0]),
    lng: float = Query(_BENGALURU_CENTER[1]),
) -> list[dict[str, Any]]:
    db_path = _ensure_db()
    kendras = load_kendras(get_settings().kendras_path)
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT kendra_id, qty, updated_at FROM stock WHERE generic_id = ?",
            (generic_id,),
        ).fetchall()
    finally:
        conn.close()

    stock_map = {r["kendra_id"]: (int(r["qty"]), float(r["updated_at"])) for r in rows}
    now = time.time()
    result: list[dict[str, Any]] = []
    for k in kendras:
        k_lat, k_lng, approx = _kendra_coords(k)
        dist = _haversine_km(lat, lng, k_lat, k_lng)
        qty, updated_at = stock_map.get(k.id, (0, now))
        result.append(
            {
                "kendra_id": k.id,
                "name": k.name,
                "distance_km": dist,
                "approx": approx,
                "qty": qty,
                "updated_at": updated_at,
            }
        )
    result.sort(key=lambda item: item["distance_km"])
    return result


class AdminVerifyRequest(BaseModel):
    pin: str = Field(..., min_length=1)


@router.post("/kendra-admin/verify")
def verify_kendra_admin(payload: AdminVerifyRequest) -> dict[str, bool]:
    if payload.pin.strip() != _admin_pin():
        raise HTTPException(status_code=401, detail="Invalid Kendra admin PIN.")
    return {"ok": True}


class BulkStockRequest(BaseModel):
    qty: int = Field(10, ge=0, le=10000)


_ALL_COMPOSITIONS_CACHE: dict[str, list[tuple[str, str, str, str]]] = {}


def _all_catalog_compositions() -> list[tuple[str, str, str, str]]:
    """Return unique (generic_id, salt, strength, form) from generics.csv + full brands catalog."""
    settings = get_settings()
    cache_key = f"{settings.generics_path}|{settings.brands_path}"
    cached = _ALL_COMPOSITIONS_CACHE.get(cache_key)
    if cached is not None:
        return cached

    items: list[tuple[str, str, str, str]] = []
    seen: set[str] = set()
    for g in load_generics(settings.generics_path):
        gid = generic_id_for(g.salt, g.strength, g.form)
        if gid not in seen:
            seen.add(gid)
            items.append((gid, g.salt, g.strength, g.form))

    try:
        db_path = ensure_brand_index(settings.brands_path)
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            for salt, strength, form in conn.execute(
                "SELECT DISTINCT salt, strength, form FROM brands ORDER BY salt ASC, strength ASC, form ASC"
            ):
                gid = generic_id_for(salt, strength, form)
                if gid not in seen:
                    seen.add(gid)
                    items.append((gid, salt, strength, form))
        finally:
            conn.close()
    except Exception:
        pass

    _ALL_COMPOSITIONS_CACHE[cache_key] = items
    return items


@router.get("/generics/stock")
def list_kendra_generics_stock(
    kendra_id: str = Query(..., min_length=1),
    q: str = Query("", description="Filter by salt, strength, or form"),
    limit: int = Query(100, ge=1, le=500),
) -> dict[str, Any]:
    db_path = _ensure_db()
    all_comps = _all_catalog_compositions()
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT generic_id, qty, updated_at FROM stock WHERE kendra_id = ?",
            (kendra_id,),
        ).fetchall()
    finally:
        conn.close()

    stock_map = {r["generic_id"]: (int(r["qty"]), float(r["updated_at"])) for r in rows}
    now = time.time()
    q_low = q.strip().lower()

    matched_rows: list[tuple[str, str, str, str]] = []
    if q_low:
        terms = q_low.split()
        for entry in all_comps:
            hay = entry[0].lower()
            if all(term in hay for term in terms):
                matched_rows.append(entry)
    else:
        matched_rows = all_comps

    items: list[dict[str, Any]] = []
    for gid, salt, strength, form in matched_rows[:limit]:
        qty, updated_at = stock_map.get(gid, (0, now))
        items.append(
            {
                "generic_id": gid,
                "salt": salt,
                "strength": strength,
                "form": form,
                "qty": qty,
                "updated_at": updated_at,
            }
        )

    return {"total": len(all_comps), "matched": len(matched_rows), "items": items}


@router.post("/kendras/{kendra_id}/stock/all")
def add_all_kendra_stock(
    kendra_id: str,
    payload: BulkStockRequest,
    x_kendra_admin_pin: str = Header(default=""),
) -> dict[str, Any]:
    if x_kendra_admin_pin.strip() != _admin_pin():
        raise HTTPException(status_code=401, detail="Kendra admin authentication required.")
    db_path = _ensure_db()
    all_comps = _all_catalog_compositions()
    now = time.time()
    rows = [(kendra_id, gid, payload.qty, now) for gid, _, _, _ in all_comps]
    conn = _connect(db_path)
    try:
        conn.executemany(
            """
            INSERT INTO stock (kendra_id, generic_id, qty, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(kendra_id, generic_id) DO UPDATE SET qty = qty + excluded.qty, updated_at = excluded.updated_at
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()
    return {"kendra_id": kendra_id, "updated_count": len(rows), "added_qty": payload.qty}


@router.put("/kendras/{kendra_id}/stock")
def update_kendra_stock(
    kendra_id: str,
    payload: StockUpdateRequest,
    x_kendra_admin_pin: str = Header(default=""),
) -> dict[str, Any]:
    if x_kendra_admin_pin.strip() != _admin_pin():
        raise HTTPException(status_code=401, detail="Kendra admin authentication required.")
    db_path = _ensure_db()
    now = time.time()
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO stock (kendra_id, generic_id, qty, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(kendra_id, generic_id) DO UPDATE SET qty = excluded.qty, updated_at = excluded.updated_at
            """,
            (kendra_id, payload.generic_id, payload.qty, now),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "kendra_id": kendra_id,
        "generic_id": payload.generic_id,
        "qty": payload.qty,
        "updated_at": now,
    }


@router.post("/orders")
def create_order(payload: CreateOrderRequest) -> dict[str, Any]:
    db_path = _ensure_db()
    kendras = {k.id: k for k in load_kendras(get_settings().kendras_path)}
    kendra = kendras.get(payload.kendra_id)
    if kendra is None:
        raise HTTPException(status_code=404, detail="Kendra not found.")

    user_lat = payload.lat if payload.lat is not None else _BENGALURU_CENTER[0]
    user_lng = payload.lng if payload.lng is not None else _BENGALURU_CENTER[1]
    k_lat, k_lng, _ = _kendra_coords(kendra)
    distance_km = _haversine_km(user_lat, user_lng, k_lat, k_lng)
    eta_min = round(15 + 5 * distance_km)

    now = time.time()
    order_id = uuid.uuid4().hex[:10]
    otp = f"{random.randint(0, 9999):04d}"

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT qty FROM stock WHERE kendra_id = ? AND generic_id = ?",
            (payload.kendra_id, payload.generic_id),
        ).fetchone()
        current_qty = int(row["qty"]) if row is not None else 0
        if payload.qty > current_qty:
            conn.rollback()
            raise HTTPException(status_code=409, detail="Insufficient stock at selected Kendra.")

        new_qty = current_qty - payload.qty
        conn.execute(
            "UPDATE stock SET qty = ?, updated_at = ? WHERE kendra_id = ? AND generic_id = ?",
            (new_qty, now, payload.kendra_id, payload.generic_id),
        )
        conn.execute(
            """
            INSERT INTO orders (id, kendra_id, generic_id, qty, otp, status, created_at, eta_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (order_id, payload.kendra_id, payload.generic_id, payload.qty, otp, "placed", now, eta_min),
        )
        conn.commit()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {
        "id": order_id,
        "kendra_id": payload.kendra_id,
        "generic_id": payload.generic_id,
        "qty": payload.qty,
        "otp": otp,
        "status": "placed",
        "eta_min": eta_min,
        "created_at": now,
    }


@router.get("/orders/{order_id}")
def get_order(order_id: str) -> dict[str, Any]:
    db_path = _ensure_db()
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT id, kendra_id, generic_id, qty, otp, status, created_at, eta_min FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail="Order not found.")

    elapsed = max(0.0, time.time() - float(row["created_at"]))
    status = "rejected" if row["status"] == "rejected" else compute_order_status(elapsed)
    return {
        "id": row["id"],
        "kendra_id": row["kendra_id"],
        "generic_id": row["generic_id"],
        "qty": int(row["qty"]),
        "otp": row["otp"],
        "status": status,
        "eta_min": int(row["eta_min"]),
        "created_at": float(row["created_at"]),
    }


@router.get("/kendras/{kendra_id}/orders")
def list_kendra_orders(
    kendra_id: str,
    x_kendra_admin_pin: str = Header(default=""),
) -> list[dict[str, Any]]:
    if x_kendra_admin_pin.strip() != _admin_pin():
        raise HTTPException(status_code=401, detail="Kendra admin authentication required.")
    db_path = _ensure_db()
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, kendra_id, generic_id, qty, otp, status, created_at, eta_min
            FROM orders
            WHERE kendra_id = ?
            ORDER BY created_at DESC
            LIMIT 20
            """,
            (kendra_id,),
        ).fetchall()
    finally:
        conn.close()

    now = time.time()
    result: list[dict[str, Any]] = []
    for row in rows:
        elapsed = max(0.0, now - float(row["created_at"]))
        status = "rejected" if row["status"] == "rejected" else compute_order_status(elapsed)
        result.append(
            {
                "id": row["id"],
                "kendra_id": row["kendra_id"],
                "generic_id": row["generic_id"],
                "qty": int(row["qty"]),
                "otp": row["otp"],
                "status": status,
                "eta_min": int(row["eta_min"]),
                "created_at": float(row["created_at"]),
            }
        )
    return result


class OrderDecisionRequest(BaseModel):
    action: str = Field(..., pattern="^(accept|reject)$")


@router.post("/orders/{order_id}/decision")
def decide_order(
    order_id: str,
    payload: OrderDecisionRequest,
    x_kendra_admin_pin: str = Header(default=""),
) -> dict[str, Any]:
    if x_kendra_admin_pin.strip() != _admin_pin():
        raise HTTPException(status_code=401, detail="Kendra admin authentication required.")
    db_path = _ensure_db()
    now = time.time()
    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT id, kendra_id, generic_id, qty, status FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if row is None:
            conn.rollback()
            raise HTTPException(status_code=404, detail="Order not found.")

        next_status = "accepted" if payload.action == "accept" else "rejected"
        if payload.action == "reject" and row["status"] != "rejected":
            conn.execute(
                """
                UPDATE stock SET qty = qty + ?, updated_at = ?
                WHERE kendra_id = ? AND generic_id = ?
                """,
                (int(row["qty"]), now, row["kendra_id"], row["generic_id"]),
            )
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (next_status, order_id))
        conn.commit()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"id": order_id, "status": next_status}
