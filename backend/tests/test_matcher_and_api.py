from dataclasses import replace
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

import main as app_main
from config import Settings, get_settings
from data_loader import (
    BRANDS_HEADERS,
    GENERICS_HEADERS,
    BrandRecord,
    GenericRecord,
    load_brands,
    load_generics,
    load_verified_brand_ids,
)
from matcher import (
    UNVERIFIED_COMPOSITION_TEXT,
    WARNING_TEXT,
    check_expiry_date,
    match_generic,
    search_brands,
)
from scripts.audit_suspicious_brands import find_suspicious_brands, is_suspicious_single_salt_brand

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_health_and_cors() -> None:
    client = TestClient(app_main.app)
    for origin in ("http://localhost:5173", "https://dawasetu.vercel.app"):
        resp = client.get("/health", headers={"Origin": origin})
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}
        assert resp.headers["access-control-allow-origin"] == origin


def test_search_exact_wrong_strength_and_unknown() -> None:
    client = TestClient(app_main.app)

    ok_resp = client.get("/search", params={"q": "Dolo 650"})
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["status"] == "ok"
    assert len(body["candidates"]) >= 1
    assert body["candidates"][0]["id"] == "1"
    assert body["candidates"][0]["strength"] == "650mg"

    # Wrong strength must NOT guess Dolo 650 or Calpol 500
    wrong_dolo = client.get("/search", params={"q": "Dolo 999"})
    assert wrong_dolo.status_code == 200
    assert wrong_dolo.json() == {"status": "not_found", "candidates": []}

    wrong_calpol = client.get("/search", params={"q": "Calpol 999"})
    assert wrong_calpol.status_code == 200
    assert wrong_calpol.json() == {"status": "not_found", "candidates": []}

    # Unknown medicine
    unknown = client.get("/search", params={"q": "NoSuchMedicine 100"})
    assert unknown.status_code == 200
    assert unknown.json() == {"status": "not_found", "candidates": []}

    # Empty query
    empty = client.get("/search", params={"q": "   "})
    assert empty.status_code == 200
    assert empty.json() == {"status": "not_found", "candidates": []}


def test_search_caps_at_three_candidates() -> None:
    brands = [
        BrandRecord(str(i), f"Dolo Variant {i}", "Paracetamol", "650mg", "Tablet", 10, 20.0)
        for i in range(1, 6)
    ]
    matches = search_brands("Dolo", brands, limit=3)
    assert len(matches) == 3


def _with_verified_ids(tmp_path: Path, monkeypatch, ids: list[str]) -> None:
    verified_csv = tmp_path / "verified_brands.csv"
    verified_csv.write_text("id\n" + "".join(f"{bid}\n" for bid in ids), encoding="utf-8")
    custom_settings = replace(get_settings(), verified_brands_path=verified_csv)
    monkeypatch.setattr(app_main, "_active_settings", lambda: custom_settings)


def test_result_hand_calculations_and_combination_salts(tmp_path: Path, monkeypatch) -> None:
    _with_verified_ids(tmp_path, monkeypatch, ["1", "7"])
    client = TestClient(app_main.app)

    # Dolo 650: MRP 32.28 / 15 = 2.15; Generic 15.00 / 15 = 1.00; Saving = 1.15; 30 tabs = 34.50
    resp = client.get("/result/1", params={"tablets_per_month": 30})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["brand"] == "Dolo 650"
    assert data["brand_price_per_tablet"] == 2.15
    assert data["generic_price_per_tablet"] == 1.00
    assert data["saving_per_tablet"] == 1.15
    assert data["monthly_saving"] == 34.50
    assert data["audio_url"] is None
    assert data["warning"] == WARNING_TEXT
    assert "34.50" in data["display_text"]["kn"]
    assert "34.50" in data["display_text"]["hi"]
    assert "34.50" in data["share_text"]

    # Augmentin 625 Duo (combination salt): 196.65 / 10 = 19.67; Generic 51.00 / 10 = 5.10; Saving = 14.57
    combo_resp = client.get("/result/7", params={"tablets_per_month": 10})
    assert combo_resp.status_code == 200
    combo = combo_resp.json()
    assert combo["status"] == "ok"
    assert combo["salt"] == "Amoxycillin + Clavulanic Acid"
    assert combo["brand_price_per_tablet"] == 19.67
    assert combo["generic_price_per_tablet"] == 5.10
    assert combo["saving_per_tablet"] == 14.57
    assert combo["monthly_saving"] == 145.70


def test_combination_salt_not_matched_by_single_salt() -> None:
    combo_brand = BrandRecord(
        "99",
        "Combo Brand",
        "Amoxycillin + Clavulanic Acid",
        "500mg + 125mg",
        "Tablet",
        10,
        190.0,
    )
    single_salt_only = [GenericRecord("Amoxycillin", "500mg", "Tablet", 10, 35.0)]
    assert match_generic(combo_brand, single_salt_only) is None


def test_strict_form_and_wrong_strength_generic_matching(tmp_path: Path, monkeypatch) -> None:
    _with_verified_ids(tmp_path, monkeypatch, ["6", "10"])
    client = TestClient(app_main.app)

    # Glycomet 500 SR must match SR Tablet (11.00/10 = 1.10), NOT plain Tablet (6.00/10 = 0.60)
    sr_resp = client.get("/result/6", params={"tablets_per_month": 30})
    assert sr_resp.status_code == 200
    sr_data = sr_resp.json()
    assert sr_data["status"] == "ok"
    assert sr_data["form"] == "SR Tablet"
    assert sr_data["generic_price_per_tablet"] == 1.10

    # Allegra 120 (120mg) has no 120mg generic (only 180mg exists) -> not_found, null prices
    mismatch = client.get("/result/10", params={"tablets_per_month": 30})
    assert mismatch.status_code == 200
    mismatch_data = mismatch.json()
    assert mismatch_data["status"] == "not_found"
    assert mismatch_data["brand"] == "Allegra 120"
    assert mismatch_data["brand_price_per_tablet"] is None
    assert mismatch_data["generic_price_per_tablet"] is None
    assert mismatch_data["saving_per_tablet"] is None
    assert mismatch_data["monthly_saving"] is None
    assert mismatch_data["audio_url"] is None
    assert mismatch_data["warning"] == WARNING_TEXT

    # Unknown ID
    unknown = client.get("/result/does-not-exist")
    assert unknown.status_code == 200
    unknown_data = unknown.json()
    assert unknown_data["status"] == "not_found"
    assert unknown_data["brand"] is None
    assert unknown_data["monthly_saving"] is None


def test_audio_url_and_serving_only_when_file_exists(tmp_path: Path, monkeypatch) -> None:
    audio_dir = tmp_path / "audio"
    (audio_dir / "hi").mkdir(parents=True)
    (audio_dir / "1.mp3").write_bytes(b"ID3-fake-kn-audio")
    (audio_dir / "hi" / "1.mp3").write_bytes(b"ID3-fake-hi-audio")
    verified_csv = tmp_path / "verified_brands.csv"
    verified_csv.write_text("id\n1\n2\n", encoding="utf-8")

    custom_settings = replace(
        get_settings(),
        audio_dir=audio_dir,
        verified_brands_path=verified_csv,
    )
    monkeypatch.setattr(app_main, "_active_settings", lambda: custom_settings)

    client = TestClient(app_main.app)

    kn_res = client.get("/result/1", params={"lang": "kn"}).json()
    assert kn_res["audio_url"] == "/audio/1.mp3"
    assert kn_res["audio_urls"] == {"kn": "/audio/1.mp3", "hi": "/audio/hi/1.mp3"}

    en_resp = client.get("/result/1", params={"lang": "en"})
    assert en_resp.status_code == 200
    assert en_resp.json()["audio_url"] == "/audio/1.mp3"

    hi_res = client.get("/result/1", params={"lang": "hi"}).json()
    assert hi_res["audio_url"] == "/audio/hi/1.mp3"

    # Brand 2 has no mp3 in temp dir -> audio_url must be null
    missing_res = client.get("/result/2").json()
    assert missing_res["audio_url"] is None

    # Direct audio downloads
    assert client.get("/audio/1.mp3").status_code == 200
    assert client.get("/audio/1.mp3").content == b"ID3-fake-kn-audio"
    assert client.get("/audio/hi/1.mp3").status_code == 200
    assert client.get("/audio/2.mp3").status_code == 404
    assert client.get("/audio/../brands.csv").status_code == 404


def test_savings_total_kendras_and_expiry_endpoints(tmp_path: Path, monkeypatch) -> None:
    _with_verified_ids(tmp_path, monkeypatch, ["1", "3", "10"])
    client = TestClient(app_main.app)

    # Dolo 650 (34.50) + Pan 40 (30 tabs: (12.85 - 1.10) * 30 = 352.50) + Allegra 120 (not_found)
    total_resp = client.post(
        "/savings-total",
        json={
            "items": [
                {"id": "1", "tablets_per_month": 30},
                {"id": "3", "tablets_per_month": 30},
                {"id": "10", "tablets_per_month": 30},
            ]
        },
    )
    assert total_resp.status_code == 200
    total_data = total_resp.json()
    assert total_data["status"] == "ok"
    assert total_data["matched_count"] == 2
    assert total_data["total_monthly_saving"] == 387.00

    # Kendras filter
    k_resp = client.get("/kendras", params={"area": "Basavanagudi"})
    assert k_resp.status_code == 200
    assert k_resp.json()["status"] == "ok"
    assert len(k_resp.json()["kendras"]) == 2

    k_none = client.get("/kendras", params={"area": "NoSuchPlace999"})
    assert k_none.status_code == 200
    assert k_none.json() == {"status": "not_found", "kendras": []}

    # Expiry check deterministic behavior
    assert check_expiry_date("01/2020", reference_date=date(2026, 12, 5))["expiry_status"] == "expired"
    assert check_expiry_date("01/2027", reference_date=date(2026, 12, 5))["expiry_status"] == "expiring_soon"
    assert check_expiry_date("12/2028", reference_date=date(2026, 12, 5))["expiry_status"] == "valid"
    assert check_expiry_date("unclear", reference_date=date(2026, 12, 5))["expiry_status"] == "unconfirmed"

    exp_resp = client.post("/expiry-check", json={"expiry_date": "01/2020"})
    assert exp_resp.status_code == 200
    assert exp_resp.json()["expiry_status"] == "expired"


def test_repo_csvs_are_valid_and_populated() -> None:
    brands = load_brands(BACKEND_DIR / "brands.csv")
    generics = load_generics(BACKEND_DIR / "generics.csv")
    verified = load_verified_brand_ids(BACKEND_DIR / "verified_brands.csv")
    assert len(brands) >= 100010
    assert len(generics) >= 10
    assert verified == frozenset()


def test_unverified_telma_examples_blocked_in_result_and_savings_total() -> None:
    client = TestClient(app_main.app)

    # Both Telma H Tablet (186903) and Telma AZ 40mg/8mg Tablet (187332) have single salt
    # in brands.csv and are not in verified_brands.csv -> must NOT suggest plain Telmisartan.
    for bid, expected_name in [
        ("186903", "Telma H Tablet"),
        ("187332", "Telma AZ 40mg/8mg Tablet"),
    ]:
        resp = client.get(f"/result/{bid}", params={"tablets_per_month": 30})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "unverified"
        assert data["verified"] is False
        assert data["brand"] == expected_name
        assert data["message"] == UNVERIFIED_COMPOSITION_TEXT
        assert "no generic" not in data["message"].lower()
        assert data["brand_price_per_tablet"] is None
        assert data["generic_price_per_tablet"] is None
        assert data["saving_per_tablet"] is None
        assert data["monthly_saving"] is None
        assert data["display_text"] is None
        assert data["share_text"] is None
        assert data["audio_url"] is None

    # /savings-total must also reject unverified items (including items already in user's basket)
    basket_resp = client.post(
        "/savings-total",
        json={
            "items": [
                {"id": "186903", "tablets_per_month": 30},
                {"id": "187332", "tablets_per_month": 30},
            ]
        },
    )
    assert basket_resp.status_code == 200
    basket_data = basket_resp.json()
    assert basket_data["status"] == "not_found"
    assert basket_data["matched_count"] == 0
    assert basket_data["total_monthly_saving"] == 0.0
    for item in basket_data["items"]:
        assert item["status"] == "unverified"
        assert item["verified"] is False
        assert item["monthly_saving"] is None
        assert item["message"] == UNVERIFIED_COMPOSITION_TEXT


def test_verified_brand_offers_generic_using_test_data(tmp_path: Path, monkeypatch) -> None:
    brands_csv = tmp_path / "brands.csv"
    brands_csv.write_text(
        ",".join(BRANDS_HEADERS)
        + "\n"
        + "v1,Verified Telma,Telmisartan,40mg,Tablet,10,72.20\n"
        + "u1,Telma H Tablet,Telmisartan,40mg,Tablet,30,530.00\n"
        + "u2,Telma AZ 40mg/8mg Tablet,Telmisartan,40mg,Tablet,10,142.50\n",
        encoding="utf-8",
    )
    generics_csv = tmp_path / "generics.csv"
    generics_csv.write_text(
        ",".join(GENERICS_HEADERS) + "\nTelmisartan,40mg,Tablet,10,12.00\n",
        encoding="utf-8",
    )
    verified_csv = tmp_path / "verified_brands.csv"
    verified_csv.write_text("id\nv1\n", encoding="utf-8")

    custom_settings = replace(
        get_settings(),
        brands_path=brands_csv,
        generics_path=generics_csv,
        verified_brands_path=verified_csv,
    )
    monkeypatch.setattr(app_main, "_active_settings", lambda: custom_settings)
    client = TestClient(app_main.app)

    verified_res = client.get("/result/v1", params={"tablets_per_month": 30}).json()
    assert verified_res["status"] == "ok"
    assert verified_res["verified"] is True
    assert verified_res["brand_price_per_tablet"] == 7.22
    assert verified_res["generic_price_per_tablet"] == 1.20
    assert verified_res["saving_per_tablet"] == 6.02
    assert verified_res["monthly_saving"] == 180.60

    unverified_res = client.get("/result/u2", params={"tablets_per_month": 30}).json()
    assert unverified_res["status"] == "unverified"
    assert unverified_res["verified"] is False
    assert unverified_res["message"] == UNVERIFIED_COMPOSITION_TEXT
    assert unverified_res["generic_price_per_tablet"] is None

    # Basket containing both verified v1 and unverified u1/u2 only counts v1 savings
    basket = client.post(
        "/savings-total",
        json={
            "items": [
                {"id": "v1", "tablets_per_month": 30},
                {"id": "u1", "tablets_per_month": 30},
                {"id": "u2", "tablets_per_month": 30},
            ]
        },
    ).json()
    assert basket["status"] == "ok"
    assert basket["matched_count"] == 1
    assert basket["total_monthly_saving"] == 180.60
    assert basket["items"][0]["status"] == "ok"
    assert basket["items"][1]["status"] == "unverified"
    assert basket["items"][2]["status"] == "unverified"


def test_audit_suspicious_brands_read_only_detection(tmp_path: Path) -> None:
    csv_path = tmp_path / "brands.csv"
    original = (
        ",".join(BRANDS_HEADERS)
        + "\n"
        + "187332,Telma AZ 40mg/8mg Tablet,Telmisartan,40mg,Tablet,10,142.50\n"
        + "186903,Telma H Tablet,Telmisartan,40mg,Tablet,30,530.00\n"
        + "1,Dolo 650,Paracetamol,650mg,Tablet,15,32.28\n"
        + "2,Syrup Sample 30mg/5ml,Ambroxol,30mg/5ml,Syrup,100,90.00\n"
        + "7,Augmentin 625 Duo,Amoxycillin + Clavulanic Acid,500mg + 125mg,Tablet,10,196.65\n"
    )
    csv_path.write_text(original, encoding="utf-8")

    flagged = find_suspicious_brands(csv_path)
    flagged_ids = [item.id for item in flagged]
    assert flagged_ids == ["187332"]
    assert not is_suspicious_single_salt_brand(
        BrandRecord("186903", "Telma H Tablet", "Telmisartan", "40mg", "Tablet", 30, 530.0)
    )
    # Audit script must never edit CSV data
    assert csv_path.read_text(encoding="utf-8") == original


def test_short_search_terms_avoid_unrelated_prefix_matches(tmp_path: Path, monkeypatch) -> None:
    # Real catalog: searching "ORS" must not return unrelated Orsacot or Orsamide brands
    client = TestClient(app_main.app)
    real_ors = client.get("/search", params={"q": "ORS"}).json()
    assert real_ors == {"status": "not_found", "candidates": []}

    # Synthetic catalog with an actual ORS brand alongside Orsacot/Orsamide
    brands_csv = tmp_path / "brands.csv"
    brands_csv.write_text(
        ",".join(BRANDS_HEADERS)
        + "\n"
        + "b1,Orsacot 6mg Tablet,Deflazacort,6mg,Tablet,10,90.00\n"
        + "b2,Orsamide 10mg Tablet,Torasemide,10mg,Tablet,10,60.00\n"
        + "b3,Electral ORS Sachet,Oral Rehydration Salts,21.8g,Powder,1,22.00\n"
        + "b4,Dolopar 650 Tablet,Paracetamol,650mg,Tablet,15,30.00\n"
        + "b5,Dolo 650 Tablet,Paracetamol,650mg,Tablet,15,32.00\n",
        encoding="utf-8",
    )
    custom_settings = replace(get_settings(), brands_path=brands_csv)
    monkeypatch.setattr(app_main, "_active_settings", lambda: custom_settings)

    ors_matches = client.get("/search", params={"q": "ORS"}).json()
    assert ors_matches["status"] == "ok"
    assert [c["id"] for c in ors_matches["candidates"]] == ["b3"]

    # Exact word "Dolo" outranks prefix "Dolopar"
    dolo_matches = client.get("/search", params={"q": "Dolo"}).json()
    assert dolo_matches["status"] == "ok"
    assert [c["id"] for c in dolo_matches["candidates"]] == ["b5", "b4"]
