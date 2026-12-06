from pathlib import Path

from fastapi.testclient import TestClient

import main as app_main
import stock


def _setup_temp_stock_db(tmp_path: Path, monkeypatch) -> Path:
    db_path = tmp_path / "stock.db"
    monkeypatch.setattr(stock, "DEFAULT_STOCK_DB_PATH", db_path)
    stock.init_stock_db(db_path)
    return db_path


def test_stock_decrement_on_order(tmp_path: Path, monkeypatch) -> None:
    _setup_temp_stock_db(tmp_path, monkeypatch)
    client = TestClient(app_main.app)
    generic_id = "Paracetamol|650mg|Tablet"

    # Unauthenticated PUT must be rejected
    assert client.put("/kendras/1/stock", json={"generic_id": generic_id, "qty": 10}).status_code == 401

    put_resp = client.put(
        "/kendras/1/stock",
        json={"generic_id": generic_id, "qty": 10},
        headers={"x-kendra-admin-pin": "1234"},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["qty"] == 10

    order_resp = client.post(
        "/orders",
        json={"kendra_id": "1", "generic_id": generic_id, "qty": 3},
    )
    assert order_resp.status_code == 200
    body = order_resp.json()
    assert body["status"] == "placed"
    assert len(body["otp"]) == 4

    stock_list = client.get("/kendras/stock", params={"generic_id": generic_id}).json()
    k1 = next(item for item in stock_list if item["kendra_id"] == "1")
    assert k1["qty"] == 7


def test_no_overselling_when_qty_exceeds_stock(tmp_path: Path, monkeypatch) -> None:
    _setup_temp_stock_db(tmp_path, monkeypatch)
    client = TestClient(app_main.app)
    generic_id = "Paracetamol|650mg|Tablet"

    client.put(
        "/kendras/2/stock",
        json={"generic_id": generic_id, "qty": 2},
        headers={"x-kendra-admin-pin": "1234"},
    )
    bad_order = client.post(
        "/orders",
        json={"kendra_id": "2", "generic_id": generic_id, "qty": 5},
    )
    assert bad_order.status_code == 409

    stock_list = client.get("/kendras/stock", params={"generic_id": generic_id}).json()
    k2 = next(item for item in stock_list if item["kendra_id"] == "2")
    assert k2["qty"] == 2


def test_order_status_progression_over_elapsed_time(tmp_path: Path, monkeypatch) -> None:
    _setup_temp_stock_db(tmp_path, monkeypatch)
    client = TestClient(app_main.app)
    generic_id = "Paracetamol|650mg|Tablet"

    t0 = 1000.0
    monkeypatch.setattr(stock.time, "time", lambda: t0)
    client.put(
        "/kendras/1/stock",
        json={"generic_id": generic_id, "qty": 5},
        headers={"x-kendra-admin-pin": "1234"},
    )
    order = client.post(
        "/orders",
        json={"kendra_id": "1", "generic_id": generic_id, "qty": 1},
    ).json()
    order_id = order["id"]

    for elapsed, expected in [
        (0, "placed"),
        (5, "accepted"),
        (12, "rider_assigned"),
        (22, "picked_up"),
        (35, "delivered"),
    ]:
        monkeypatch.setattr(stock.time, "time", lambda e=elapsed: t0 + e)
        resp = client.get(f"/orders/{order_id}")
        assert resp.status_code == 200
        assert resp.json()["status"] == expected
