from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main  # noqa: E402
from data_loader import (  # noqa: E402
    BrandRecord,
    DataValidationError,
    GenericRecord,
    load_brands,
    load_generics,
    load_salt_aliases,
)
from matcher import build_result, match_generic, match_generics  # noqa: E402


def test_cetirizine_brands_match_jan_aushadhi_generic() -> None:
    brands = load_brands()
    generics = load_generics()

    # 29980: Cetirizine 10mg Tablet
    # 82237: Genericart Cetirizine Hydrochloride 10mg Tablet
    for brand_id in ("29980", "82237"):
        res = build_result(
            brand_id=brand_id,
            tablets_per_month=30,
            brands=brands,
            generics=generics,
            audio_dir=BACKEND_DIR / "audio",
            lang="kn",
        )
        assert res["status"] == "ok"
        assert res["generic_name"] == "Cetirizine Hydrochloride IP 10 mg Tablet"
        assert (
            res["matched_via"]
            == "Same active ingredient: Cetirizine Hydrochloride, 10 mg, Tablet"
        )
        assert res["generic_price_per_tablet"] == 0.35
        assert len(res["generics"]) == 1
        assert res["generics"][0]["name"] == "Cetirizine Hydrochloride IP 10 mg Tablet"
        assert "kn" in res["display_text"] and "hi" in res["display_text"]


def test_cetirizine_search_and_result_via_api() -> None:
    client = TestClient(app_main.app)
    resp = client.get("/result/29980", params={"tablets_per_month": 30, "lang": "en"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["generic_name"] == "Cetirizine Hydrochloride IP 10 mg Tablet"
    assert (
        data["matched_via"]
        == "Same active ingredient: Cetirizine Hydrochloride, 10 mg, Tablet"
    )


def test_safety_rules_must_not_match() -> None:
    generics = [
        GenericRecord("Paracetamol", "650mg", "Tablet", 15, 15.0),
        GenericRecord("Metformin Hydrochloride", "500mg", "SR Tablet", 10, 11.0),
        GenericRecord("Cetirizine Hydrochloride IP", "10 mg", "Tablet", 10, 3.5),
        GenericRecord("Amoxycillin + Clavulanic Acid", "500mg + 125mg", "Tablet", 10, 51.0),
    ]

    # Paracetamol 500 vs 650
    assert (
        match_generic(BrandRecord("b1", "P500", "Paracetamol", "500mg", "Tablet", 10, 20.0), generics)
        is None
    )
    # Metformin 500 Tablet vs Metformin 500 SR Tablet
    assert (
        match_generic(BrandRecord("b2", "Met500", "Metformin", "500mg", "Tablet", 10, 20.0), generics)
        is None
    )
    # Tablet vs Syrup of same salt
    assert (
        match_generic(
            BrandRecord("b3", "Cet Syrup", "Cetirizine", "10mg", "Syrup", 1, 40.0), generics
        )
        is None
    )
    # Combination vs single-salt product
    assert (
        match_generic(
            BrandRecord("b4", "Amox 500", "Amoxycillin", "500mg", "Tablet", 10, 60.0), generics
        )
        is None
    )
    # Special tablet forms must NOT match plain tablet
    for special_form in ("Chewable Tablet", "Dispersible Tablet", "ODT", "ER Tablet", "DR Tablet", "Capsule"):
        assert (
            match_generic(
                BrandRecord("b5", "Cet Special", "Cetirizine", "10mg", special_form, 10, 30.0),
                generics,
            )
            is None
        )


def test_normalization_strength_form_pharmacopoeia_and_combination_order() -> None:
    generics = [
        GenericRecord("Clavulanate + Amoxicillin USP", "125 mg + 500 MG", "Film Coated Tablet", 10, 51.0),
        GenericRecord("Paracetamol BP", "125 mg / 5 ml", "Syrup", 1, 25.0),
        GenericRecord("Vitamin D3", "60000 IU", "Capsule", 4, 40.0),
    ]

    # Combination order-independent + salt aliases + USP + Film Coated Tablet
    b_combo = BrandRecord(
        "c1", "Augmentin", "Amoxycillin + Clavulanic Acid", "500mg + 125mg", "Tablets", 10, 190.0
    )
    assert match_generic(b_combo, generics) is not None

    # Per-volume strength with spaces vs compact
    b_syrup = BrandRecord("c2", "Calpol", "Acetaminophen", "125mg/5ml", "Syrup", 1, 50.0)
    assert match_generic(b_syrup, generics) is not None

    # IU strength
    b_iu = BrandRecord("c3", "D3", "Vitamin D3", "60000iu", "Capsules", 4, 120.0)
    assert match_generic(b_iu, generics) is not None


def test_multiple_matching_generics_sorted_cheapest_first() -> None:
    generics = [
        GenericRecord("Cetirizine Hydrochloride", "10mg", "Tablet", 10, 8.00),
        GenericRecord("Cetirizine IP", "10 mg", "Tablet", 10, 3.50),
        GenericRecord("Cetirizine HCl", "10mg", "Film Coated Tablet", 10, 5.00),
    ]
    brand = BrandRecord("b1", "Cetirizine 10", "Cetirizine", "10mg", "Tablet", 10, 20.0)
    matches = match_generics(brand, generics)
    assert [g.price for g in matches] == [3.50, 5.00, 8.00]


def test_load_salt_aliases_strict_validation(tmp_path: Path) -> None:
    assert "cetirizine hydrochloride" in load_salt_aliases()

    bad_csv = tmp_path / "salt_aliases.csv"
    bad_csv.write_text("canonical_salt,alias\ncetirizine,cetirizine hcl\nlevocetirizine,cetirizine hcl\n", encoding="utf-8")
    with pytest.raises(DataValidationError):
        load_salt_aliases(bad_csv)
