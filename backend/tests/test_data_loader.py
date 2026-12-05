from pathlib import Path

import pytest

from data_loader import (
    BRANDS_HEADERS,
    GENERICS_HEADERS,
    KENDRAS_HEADERS,
    VERIFIED_BRANDS_HEADERS,
    DataValidationError,
    load_brands,
    load_generics,
    load_kendras,
    load_verified_brand_ids,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_headers_only_csv_files_load_cleanly(tmp_path: Path) -> None:
    brands_csv = tmp_path / "brands.csv"
    generics_csv = tmp_path / "generics.csv"
    kendras_csv = tmp_path / "kendras.csv"
    brands_csv.write_text(",".join(BRANDS_HEADERS) + "\n", encoding="utf-8")
    generics_csv.write_text(",".join(GENERICS_HEADERS) + "\n", encoding="utf-8")
    kendras_csv.write_text(",".join(KENDRAS_HEADERS) + "\n", encoding="utf-8")

    assert load_brands(brands_csv) == []
    assert load_generics(generics_csv) == []
    assert load_kendras(kendras_csv) == []


def test_repo_csv_files_load_cleanly() -> None:
    assert len(load_brands(BACKEND_DIR / "brands.csv")) >= 8
    assert len(load_generics(BACKEND_DIR / "generics.csv")) >= 8
    assert len(load_kendras(BACKEND_DIR / "kendras.csv")) >= 1


def test_load_brands_valid_rows(tmp_path: Path) -> None:
    csv_path = tmp_path / "brands.csv"
    csv_path.write_text(
        ",".join(BRANDS_HEADERS)
        + "\n"
        + "1,Test Brand A,Test Salt A,500mg,Tablet,10,45.50\n"
        + "2,Test Brand B,Salt X + Salt Y,500mg + 50mg,Tablet,15,120\n",
        encoding="utf-8",
    )

    rows = load_brands(csv_path)
    assert len(rows) == 2
    assert rows[0].id == "1"
    assert rows[0].pack_size == 10
    assert rows[0].mrp == 45.5
    assert rows[1].salt == "Salt X + Salt Y"


def test_load_generics_valid_rows_with_bom(tmp_path: Path) -> None:
    csv_path = tmp_path / "generics.csv"
    csv_path.write_text(
        "\ufeff"
        + ",".join(GENERICS_HEADERS)
        + "\n"
        + "Test Salt A,500mg,Tablet,10,12.00\n",
        encoding="utf-8",
    )

    rows = load_generics(csv_path)
    assert len(rows) == 1
    assert rows[0].pack_size == 10
    assert rows[0].price == 12.0


@pytest.mark.parametrize(
    "content",
    [
        "",
        "id,brand,salt,strength,form,pack_size\n",
        "wrong,brand,salt,strength,form,pack_size,mrp\n",
        ",".join(BRANDS_HEADERS) + "\n1,,Salt,500mg,Tablet,10,20\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,   ,500mg,Tablet,10,20\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,0,20\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,-5,20\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10.5,20\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,abc,20\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10,0\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10,-10\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10,nan\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10,inf\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10,free\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10\n",
        ",".join(BRANDS_HEADERS) + "\n1,Brand,Salt,500mg,Tablet,10,20,extra\n",
        ",".join(BRANDS_HEADERS) + "\n1,BrandA,Salt,500mg,Tablet,10,20\n1,BrandB,Salt,500mg,Tablet,10,25\n",
    ],
)
def test_load_brands_rejects_invalid_data(tmp_path: Path, content: str) -> None:
    csv_path = tmp_path / "brands.csv"
    csv_path.write_text(content, encoding="utf-8")
    with pytest.raises(DataValidationError):
        load_brands(csv_path)


@pytest.mark.parametrize(
    "content",
    [
        "",
        "salt,strength,form,pack_size\n",
        ",".join(GENERICS_HEADERS) + "\n,500mg,Tablet,10,12\n",
        ",".join(GENERICS_HEADERS) + "\nSalt,500mg,,10,12\n",
        ",".join(GENERICS_HEADERS) + "\nSalt,500mg,Tablet,0,12\n",
        ",".join(GENERICS_HEADERS) + "\nSalt,500mg,Tablet,10,0\n",
        ",".join(GENERICS_HEADERS) + "\nSalt,500mg,Tablet,10,abc\n",
        ",".join(GENERICS_HEADERS) + "\nSalt,500mg,Tablet,10\n",
    ],
)
def test_load_generics_rejects_invalid_data(tmp_path: Path, content: str) -> None:
    csv_path = tmp_path / "generics.csv"
    csv_path.write_text(content, encoding="utf-8")
    with pytest.raises(DataValidationError):
        load_generics(csv_path)


def test_missing_file_raises_validation_error(tmp_path: Path) -> None:
    with pytest.raises(DataValidationError):
        load_brands(tmp_path / "does_not_exist.csv")
    with pytest.raises(DataValidationError):
        load_generics(tmp_path / "does_not_exist.csv")
    with pytest.raises(DataValidationError):
        load_verified_brand_ids(tmp_path / "does_not_exist.csv")


def test_load_verified_brand_ids(tmp_path: Path) -> None:
    # Default repo verified_brands.csv starts headers-only
    assert load_verified_brand_ids(BACKEND_DIR / "verified_brands.csv") == frozenset()

    valid_csv = tmp_path / "verified_brands.csv"
    valid_csv.write_text("id\n1\n7\n1\n", encoding="utf-8")
    assert load_verified_brand_ids(valid_csv) == frozenset({"1", "7"})

    bad_csv = tmp_path / "bad_verified.csv"
    bad_csv.write_text("brand_id\n1\n", encoding="utf-8")
    with pytest.raises(DataValidationError):
        load_verified_brand_ids(bad_csv)

    empty_id_csv = tmp_path / "empty_id.csv"
    empty_id_csv.write_text(",".join(VERIFIED_BRANDS_HEADERS) + "\n   \n", encoding="utf-8")
    with pytest.raises(DataValidationError):
        load_verified_brand_ids(empty_id_csv)
