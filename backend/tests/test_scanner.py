from dataclasses import replace
from io import BytesIO

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

import main as app_main
import scanner
from config import get_settings
from scanner import (
    ScanError,
    parse_prescription_json,
    parse_prescription_ocr_lines,
    parse_prescription_ocr_text,
    parse_vision_json,
)


def _make_png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (64, 64), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_parse_vision_json_ignores_salts_and_prices_and_rejects_unsure() -> None:
    # Even if an adversarial model returns salt/price, only brand/strength/expiry/readable are extracted.
    parsed = parse_vision_json(
        '```json\n{"brand": "Dolo 650", "strength": "650mg", "salt": "Fake", "price": 999, "expiry_date": "08/2028", "readable": true, "confidence": "high"}\n```'
    )
    assert parsed.readable is True
    assert parsed.brand == "Dolo 650"
    assert parsed.strength == "650mg"
    assert parsed.expiry_date == "08/2028"
    assert not hasattr(parsed, "salt")
    assert not hasattr(parsed, "price")

    low_conf = parse_vision_json(
        '{"brand": "Dolo 650", "strength": "650mg", "readable": true, "confidence": "low"}'
    )
    assert low_conf.readable is False
    assert low_conf.brand is None

    unreadable = parse_vision_json(
        '{"brand": null, "strength": null, "readable": false, "confidence": "low"}'
    )
    assert unreadable.readable is False

    bad_json = parse_vision_json("not valid json")
    assert bad_json.readable is False


def test_scan_clear_combo_wrong_strength_and_blurry(monkeypatch) -> None:
    client = TestClient(app_main.app)
    img_bytes = _make_png_bytes()

    async def mock_clear(raw: bytes, settings) -> scanner.ScanExtraction:
        return scanner.ScanExtraction(
            brand="Dolo 650",
            strength="650mg",
            expiry_date="12/2028",
            readable=True,
        )

    monkeypatch.setattr(app_main, "extract_strip_info", mock_clear)
    resp = client.post("/scan", files={"photo": ("strip.png", img_bytes, "image/png")})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["candidates"][0]["id"] == "1"
    assert body["detected_expiry"] == "12/2028"
    assert body["expiry_status"] == "valid"

    # Combination shorthand "625mg" for Augmentin 625 Duo
    async def mock_combo(raw: bytes, settings) -> scanner.ScanExtraction:
        return scanner.ScanExtraction(
            brand="Augmentin 625 Duo",
            strength="625mg",
            expiry_date=None,
            readable=True,
        )

    monkeypatch.setattr(app_main, "extract_strip_info", mock_combo)
    combo_resp = client.post("/scan", files={"photo": ("combo.png", img_bytes, "image/png")})
    assert combo_resp.status_code == 200
    assert combo_resp.json()["status"] == "ok"
    assert combo_resp.json()["candidates"][0]["id"] == "7"

    # Wrong strength from strip -> must return not_found
    async def mock_wrong_strength(raw: bytes, settings) -> scanner.ScanExtraction:
        return scanner.ScanExtraction(
            brand="Dolo",
            strength="999mg",
            expiry_date=None,
            readable=True,
        )

    monkeypatch.setattr(app_main, "extract_strip_info", mock_wrong_strength)
    wrong_resp = client.post("/scan", files={"photo": ("wrong.png", img_bytes, "image/png")})
    assert wrong_resp.status_code == 200
    assert wrong_resp.json()["status"] == "not_found"
    assert wrong_resp.json()["candidates"] == []

    # Blurry / unreadable -> must return not_found
    async def mock_blurry(raw: bytes, settings) -> scanner.ScanExtraction:
        return scanner.ScanExtraction(
            brand=None,
            strength=None,
            expiry_date=None,
            readable=False,
        )

    monkeypatch.setattr(app_main, "extract_strip_info", mock_blurry)
    blur_resp = client.post("/scan", files={"photo": ("blur.png", img_bytes, "image/png")})
    assert blur_resp.status_code == 200
    assert blur_resp.json()["status"] == "not_found"
    assert blur_resp.json()["candidates"] == []


def test_scan_rejects_empty_wrong_type_oversized_timeout_and_missing_key(monkeypatch) -> None:
    client = TestClient(app_main.app)

    # Empty upload
    empty_resp = client.post("/scan", files={"photo": ("empty.png", b"", "image/png")})
    assert empty_resp.status_code == 400

    # Wrong file type disguised as .jpg
    bad_resp = client.post(
        "/scan",
        files={"photo": ("fake.jpg", b"not actually an image file", "image/jpeg")},
    )
    assert bad_resp.status_code == 415

    # Oversized upload
    small_limit_settings = replace(get_settings(), scan_max_bytes=100)
    monkeypatch.setattr(app_main, "_active_settings", lambda: small_limit_settings)
    large_resp = client.post(
        "/scan",
        files={"photo": ("big.png", _make_png_bytes(), "image/png")},
    )
    assert large_resp.status_code == 413

    # Restore normal limit without keys -> 503
    no_key_settings = replace(get_settings(), gemini_api_key="", openai_api_key="")
    monkeypatch.setattr(app_main, "_active_settings", lambda: no_key_settings)
    no_key_resp = client.post(
        "/scan",
        files={"photo": ("strip.png", _make_png_bytes(), "image/png")},
    )
    assert no_key_resp.status_code == 503

    # Timeout from vision client -> 504
    keyed_settings = replace(get_settings(), gemini_api_key="test-key-not-real")
    monkeypatch.setattr(app_main, "_active_settings", lambda: keyed_settings)

    class TimeoutAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

        async def post(self, *args, **kwargs):
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(scanner.httpx, "AsyncClient", TimeoutAsyncClient)
    timeout_resp = client.post(
        "/scan",
        files={"photo": ("strip.png", _make_png_bytes(), "image/png")},
    )
    assert timeout_resp.status_code == 504


def test_parse_prescription_json_preserves_nulls_ignores_extra_fields_and_allows_empty() -> None:
    parsed = parse_prescription_json(
        """```json
        {
          "medicines": [
            {
              "name": "Dolo 650",
              "strength": "650mg",
              "instructions": "1 tab SOS for fever",
              "unclear": false,
              "salt": "Ignored",
              "dosage_advice": "Take 3 times daily"
            },
            {
              "name": null,
              "strength": "40mg",
              "instructions": "",
              "unclear": false
            },
            {
              "name": null,
              "strength": null,
              "instructions": null,
              "unclear": true
            }
          ]
        }
        ```"""
    )
    assert len(parsed) == 2
    assert parsed[0] == scanner.PrescriptionMedicine(
        name="Dolo 650",
        strength="650mg",
        instructions="1 tab SOS for fever",
        unclear=False,
    )
    assert not hasattr(parsed[0], "salt")
    assert not hasattr(parsed[0], "dosage_advice")

    # Null name automatically forces unclear=True; blank string instructions become None.
    assert parsed[1] == scanner.PrescriptionMedicine(
        name=None,
        strength="40mg",
        instructions=None,
        unclear=True,
    )

    assert parse_prescription_json('{"medicines": []}') == []
    assert parse_prescription_json("not valid json") == []


def test_scan_prescription_endpoint_returns_medicines_empty_and_same_validation(monkeypatch) -> None:
    client = TestClient(app_main.app)
    img_bytes = _make_png_bytes()

    async def mock_rx(raw: bytes, settings) -> list[scanner.PrescriptionMedicine]:
        return [
            scanner.PrescriptionMedicine(
                name="Telma H",
                strength=None,
                instructions="1 tab OD before breakfast",
                unclear=True,
            )
        ]

    monkeypatch.setattr(app_main, "extract_prescription_info", mock_rx)
    resp = client.post(
        "/scan-prescription",
        files={"photo": ("rx.png", img_bytes, "image/png")},
    )
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "medicines": [
            {
                "name": "Telma H",
                "strength": None,
                "instructions": "1 tab OD before breakfast",
                "unclear": True,
            }
        ],
    }

    async def mock_empty_rx(raw: bytes, settings) -> list[scanner.PrescriptionMedicine]:
        return []

    monkeypatch.setattr(app_main, "extract_prescription_info", mock_empty_rx)
    empty_list_resp = client.post(
        "/scan-prescription",
        files={"photo": ("rx-empty.png", img_bytes, "image/png")},
    )
    assert empty_list_resp.status_code == 200
    assert empty_list_resp.json() == {"status": "ok", "medicines": []}


def test_scan_prescription_rejects_empty_wrong_type_oversized_timeout_and_missing_key(
    monkeypatch,
) -> None:
    client = TestClient(app_main.app)
    img_bytes = _make_png_bytes()

    assert (
        client.post(
            "/scan-prescription",
            files={"photo": ("empty.png", b"", "image/png")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/scan-prescription",
            files={"photo": ("fake.jpg", b"not an image", "image/jpeg")},
        ).status_code
        == 415
    )

    small_limit = replace(get_settings(), scan_max_bytes=100)
    monkeypatch.setattr(app_main, "_active_settings", lambda: small_limit)
    assert (
        client.post(
            "/scan-prescription",
            files={"photo": ("big.png", img_bytes, "image/png")},
        ).status_code
        == 413
    )

    no_keys_vision = replace(
        get_settings(),
        prescription_ocr_engine="vision",
        gemini_api_key="",
        openai_api_key="",
    )
    monkeypatch.setattr(app_main, "_active_settings", lambda: no_keys_vision)
    assert (
        client.post(
            "/scan-prescription",
            files={"photo": ("rx.png", img_bytes, "image/png")},
        ).status_code
        == 503
    )

    keyed_vision = replace(
        get_settings(),
        prescription_ocr_engine="vision",
        gemini_api_key="test-key-not-real",
    )
    monkeypatch.setattr(app_main, "_active_settings", lambda: keyed_vision)

    class TimeoutAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

        async def post(self, *args, **kwargs):
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(scanner.httpx, "AsyncClient", TimeoutAsyncClient)
    assert (
        client.post(
            "/scan-prescription",
            files={"photo": ("rx.png", img_bytes, "image/png")},
        ).status_code
        == 504
    )

    # Tesseract mode: missing binary -> 503, timeout -> 504
    tesseract_settings = replace(get_settings(), prescription_ocr_engine="tesseract")
    monkeypatch.setattr(app_main, "_active_settings", lambda: tesseract_settings)
    monkeypatch.setattr(scanner, "_resolve_tesseract_cmd", lambda _settings: None)
    assert (
        client.post(
            "/scan-prescription",
            files={"photo": ("rx.png", img_bytes, "image/png")},
        ).status_code
        == 503
    )

    monkeypatch.setattr(scanner, "_resolve_tesseract_cmd", lambda _settings: "tesseract")

    def raise_timeout(*_args, **_kwargs):
        raise ScanError(504, "Prescription scan timed out.")

    monkeypatch.setattr(scanner, "_run_tesseract_prescription_sync", raise_timeout)
    assert (
        client.post(
            "/scan-prescription",
            files={"photo": ("rx.png", img_bytes, "image/png")},
        ).status_code
        == 504
    )


def test_parse_prescription_ocr_lines_skips_headers_and_flags_unclear() -> None:
    sample_text = "\n".join(
        [
            "Dr. Sharma Clinic",
            "Patient Name: Ramesh Kumar  Age: 58",
            "Diagnosis: Viral Fever",
            "1. Tab. Dolo 650mg 1-0-1 after food x 5 days",
            "2) Tab. Pan 40 mg OD before breakfast",
            "3. Augmentin 625 Duo 500mg + 125mg BD x 5 days",
            "Tab. Telma H OD before breakfast",
            "Advice: Drink plenty of water",
        ]
    )
    meds = parse_prescription_ocr_text(sample_text)
    assert len(meds) == 4

    assert meds[0] == scanner.PrescriptionMedicine(
        name="Dolo",
        strength="650mg",
        instructions="1-0-1 after food x 5 days",
        unclear=False,
    )
    assert meds[1] == scanner.PrescriptionMedicine(
        name="Pan",
        strength="40mg",
        instructions="OD before breakfast",
        unclear=False,
    )
    assert meds[2] == scanner.PrescriptionMedicine(
        name="Augmentin 625 Duo",
        strength="500mg + 125mg",
        instructions="BD x 5 days",
        unclear=False,
    )
    # Missing strength -> unclear=True
    assert meds[3] == scanner.PrescriptionMedicine(
        name="Telma H",
        strength=None,
        instructions="OD before breakfast",
        unclear=True,
    )

    low_conf = parse_prescription_ocr_lines([("Tab. Dolo 650mg 1-0-1", 42.0)])
    assert len(low_conf) == 1
    assert low_conf[0].unclear is True


def test_scan_prescription_real_tesseract_ocr_on_rendered_prescription() -> None:
    settings = replace(get_settings(), prescription_ocr_engine="tesseract")
    if scanner._resolve_tesseract_cmd(settings) is None:
        return

    img = Image.new("RGB", (1200, 620), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 34)
    except OSError:
        font = ImageFont.load_default()

    lines = [
        "Dr. Rao Clinic, Bengaluru",
        "Patient: Sita Devi",
        "1. Tab. Dolo 650mg 1-0-1 after food",
        "2. Tab. Pan 40mg OD before breakfast",
    ]
    y = 40
    for line in lines:
        draw.text((50, y), line, fill="black", font=font)
        y += 95

    buf = BytesIO()
    img.save(buf, format="PNG")

    client = TestClient(app_main.app)
    resp = client.post(
        "/scan-prescription",
        files={"photo": ("rx_real.png", buf.getvalue(), "image/png")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    names = " ".join((m.get("name") or "").lower() for m in body["medicines"])
    assert "dolo" in names
    assert "pan" in names


def test_scanner_logs_provider_status_and_error_without_keys_or_images(monkeypatch, caplog) -> None:
    client = TestClient(app_main.app)
    img_bytes = _make_png_bytes()
    secret_key = "SUPER_SECRET_GEMINI_KEY_VALUE"
    keyed_settings = replace(get_settings(), gemini_api_key=secret_key)
    monkeypatch.setattr(app_main, "_active_settings", lambda: keyed_settings)

    class ErrorAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

        async def post(self, url, json=None, headers=None, **kwargs):
            return httpx.Response(
                status_code=429,
                json={"error": {"message": "Quota exceeded for vision model"}},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(scanner.httpx, "AsyncClient", ErrorAsyncClient)
    with caplog.at_level("WARNING", logger="scanner"):
        resp = client.post(
            "/scan",
            files={"photo": ("strip.png", img_bytes, "image/png")},
        )

    assert resp.status_code == 502
    assert "429" in caplog.text
    assert "Quota exceeded for vision model" in caplog.text
    assert secret_key not in caplog.text
    assert "data:image" not in caplog.text
    assert "iVBORw0KGgo" not in caplog.text
