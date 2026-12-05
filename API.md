# DawaSetu API Contract

Base URL (local development): `http://localhost:8000`

No authentication or login is required.  
Strict safety rules: matches require identical `salt`, `strength`, and `form`. When uncertain or unavailable, the API returns `status: "not_found"`. No dosage advice is provided.

---

## Core Endpoints (Must Have)

### 1. `GET /health`

Check that the backend server is reachable.

**Response (`200 OK`)**

```json
{
  "status": "ok"
}
```

---

### 2. `GET /search?q=<query>`

Typed search backup when scanning fails or user types a medicine name. Returns at most **3** candidates. Rejects wrong numeric strengths (e.g., querying `"Dolo 500"` when only `"Dolo 650"` exists returns `"not_found"`).

**Query Parameters**

| Name | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `q` | `string` | Yes | Brand name, strength, or salt query |

**Response (`200 OK`) — Match(es) Found**

```json
{
  "status": "ok",
  "candidates": [
    {
      "id": "1",
      "brand": "Dolo 650",
      "salt": "Paracetamol",
      "strength": "650mg",
      "form": "Tablet"
    }
  ]
}
```

**Response (`200 OK`) — Not Found**

```json
{
  "status": "not_found",
  "candidates": []
}
```

---

### 3. `POST /scan`

Upload a photo of a printed medicine strip. Vision extracts ONLY brand, strength, and optional printed expiry date, then matches strictly against the backend CSV catalog. Returns at most **3** candidates.

**Request**

- `Content-Type`: `multipart/form-data`
- Form field: `photo` (JPG, PNG, or WEBP image, max 10 MB)

**Response (`200 OK`) — Match(es) Found**

```json
{
  "status": "ok",
  "candidates": [
    {
      "id": "1",
      "brand": "Dolo 650",
      "salt": "Paracetamol",
      "strength": "650mg",
      "form": "Tablet"
    }
  ],
  "detected_expiry": "08/2027",
  "expiry_status": "valid"
}
```

**Response (`200 OK`) — Unreadable / Unsure / Not Found**

```json
{
  "status": "not_found",
  "candidates": [],
  "detected_expiry": null,
  "expiry_status": "unconfirmed"
}
```

**Expiry Status Values:** `"valid"` | `"expiring_soon"` | `"expired"` | `"unconfirmed"`

**Error Responses**

- `400 Bad Request` — Empty image upload
- `413 Payload Too Large` — Image exceeds 10 MB
- `415 Unsupported Media Type` — File is not a valid JPG/PNG/WEBP image
- `502` / `503` / `504` — Vision API error, missing key, or timeout (`{"detail": "..."}` — prompt user to use typed search)

---

### 4. `GET /result/{id}?tablets_per_month=30&lang=kn`

Fetch confirmed medicine details, exact Jan Aushadhi generic match (`salt`, `strength`, and `form` all agree), savings per tablet and per month, Kannada/Hindi audio URLs (when `.mp3` files exist), display text, WhatsApp share text, and safety warning.

**Path Parameters**

| Name | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `id` | `string` | Yes | Candidate `id` confirmed by the user |

**Query Parameters**

| Name | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `tablets_per_month` | `integer` | No | `30` | Tablet/unit count per month (`1`–`1000`) |
| `lang` | `string` | No | `"kn"` | Display/audio language: `"en"`, `"kn"` (Kannada), or `"hi"` (Hindi) |

**Response (`200 OK`) — Exact Generic Found**

```json
{
  "status": "ok",
  "brand": "Dolo 650",
  "salt": "Paracetamol",
  "strength": "650mg",
  "form": "Tablet",
  "generic_name": "Paracetamol 650mg Tablet",
  "matched_via": "Same active ingredient: Paracetamol, 650mg, Tablet",
  "generics": [
    {
      "name": "Paracetamol 650mg Tablet",
      "salt": "Paracetamol",
      "strength": "650mg",
      "form": "Tablet",
      "pack_size": 15,
      "price": 15.0,
      "price_per_tablet": 1.0
    }
  ],
  "brand_price_per_tablet": 2.15,
  "generic_price_per_tablet": 1.0,
  "saving_per_tablet": 1.15,
  "monthly_saving": 34.5,
  "audio_url": "/audio/1.mp3",
  "audio_urls": {
    "kn": "/audio/1.mp3",
    "hi": "/audio/hi/1.mp3"
  },
  "display_text": {
    "en": "...",
    "kn": "...",
    "hi": "..."
  },
  "share_text": "DawaSetu Savings Check...",
  "warning": "Ask a doctor or pharmacist before switching"
}
```

- `audio_url` (and `audio_urls.kn` / `audio_urls.hi`) is `null` unless the `.mp3` recording exists on disk. When non-null, prefix with the backend base URL (e.g., `http://localhost:8000/audio/1.mp3`).

**Response (`200 OK`) — No Exact Generic Match (or Unknown ID)**

```json
{
  "status": "not_found",
  "brand": "Allegra 120",
  "salt": "Fexofenadine",
  "strength": "120mg",
  "form": "Tablet",
  "brand_price_per_tablet": null,
  "generic_price_per_tablet": null,
  "saving_per_tablet": null,
  "monthly_saving": null,
  "audio_url": null,
  "audio_urls": {
    "kn": null,
    "hi": null
  },
  "display_text": null,
  "share_text": null,
  "warning": "Ask a doctor or pharmacist before switching"
}
```

*(If `id` itself does not exist, `brand`, `salt`, `strength`, and `form` are also `null`.)*

---

## Additional Feature Endpoints

### 5. `POST /savings-total` (Monthly Savings Total Across Medicines)

Calculate combined monthly savings across multiple confirmed medicines.

**Request Body (`application/json`)**

```json
{
  "items": [
    { "id": "1", "tablets_per_month": 30 },
    { "id": "3", "tablets_per_month": 30 }
  ],
  "lang": "kn"
}
```

**Response (`200 OK`)**

```json
{
  "status": "ok",
  "matched_count": 2,
  "total_monthly_saving": 387.0,
  "items": [
    { "id": "1", "tablets_per_month": 30, "status": "ok", "...": "..." }
  ],
  "warning": "Ask a doctor or pharmacist before switching"
}
```

---

### 6. `GET /kendras?area=<query>` (Nearest Kendra)

Return Jan Aushadhi Kendras filtered by area, city, address, or PIN code (returns all configured Kendras when `area` is empty).

**Response (`200 OK`)**

```json
{
  "status": "ok",
  "kendras": [
    {
      "id": "1",
      "name": "Pradhan Mantri Bhartiya Jan Aushadhi Kendra - Basavanagudi (Shankarapuram)",
      "area": "Basavanagudi",
      "city": "Bengaluru",
      "address": "Shankara Math Premises, 1st Cross, Shankarapuram, Basavanagudi, Bengaluru, Karnataka",
      "pincode": "560070"
    }
  ]
}
```

---

### 7. `POST /expiry-check` (Expiry Warning Verification)

Evaluate a user-confirmed or edited expiry string (`"08/2027"`, `"AUG 2027"`, `"15/08/2027"`).

**Request Body (`application/json`)**

```json
{
  "expiry_date": "08/2027"
}
```

**Response (`200 OK`)**

```json
{
  "expiry_date": "08/2027",
  "parsed_date": "2027-08-31",
  "expiry_status": "valid",
  "days_remaining": 269,
  "message": "Expiry date confirmed (08/2027)."
}
```

---

### 8. `GET /audio/{file_path}` (Kannada & Hindi Audio Files)

Serves `.mp3` files from `backend/audio/` (`<id>.mp3` for Kannada, `hi/<id>.mp3` for Hindi) when present, or `404` if missing.

---

## Frontend Integration Notes

1. **Always require user confirmation** before calling `GET /result/{id}`.
2. **Confirm expiry date** when `detected_expiry` is returned (and prompt user to check the strip if `null` / `"unconfirmed"`).
3. **Large buttons & icons** for accessibility; provide a prominent **Replay** button for audio and allow switching between Kannada (`lang=kn`) and Hindi (`lang=hi`).
4. **Show text when audio is missing** (`audio_url === null` -> render `display_text.kn` / `display_text.hi` / `display_text.en`).
5. **Share with family (WhatsApp)**: `https://wa.me/?text=${encodeURIComponent(result.share_text)}`.
6. **Always display `warning`**: `"Ask a doctor or pharmacist before switching"`.
