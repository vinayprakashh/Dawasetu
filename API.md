# DawaSetu API Contract

Base URL (local development): `http://localhost:8000`

No authentication or login is required.  
Strict safety rules: matches require identical `salt`, `strength`, and `form`. When uncertain or unavailable, the API returns `status: "not_found"`. No dosage advice is provided.

---

## 1. Health Check

### `GET /health`

Check that the backend server is reachable.

**Response (`200 OK`)**

```json
{
  "status": "ok"
}
```

---

## 2. Search Medicines

### `GET /search?q=<query>`

Search known branded medicines by typed name/query. Returns at most **3** candidates.

**Query Parameters**

| Name | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `q` | `string` | Yes | Medicine brand or search text |

**Response (`200 OK`) — Match(es) Found**

```json
{
  "status": "ok",
  "candidates": [
    {
      "id": "1",
      "brand": "Example Brand 500",
      "salt": "Example Salt",
      "strength": "500mg",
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

*(Note: The payload above is structural; actual medicines come exclusively from the backend CSV catalog.)*

---

## 3. Scan Medicine Strip

### `POST /scan`

Upload a photo of a printed medicine strip. Extracts brand and strength, then matches against the backend CSV catalog. Returns at most **3** candidates using the exact same response shape as `GET /search`.

**Request**

- `Content-Type`: `multipart/form-data`
- Form field: `photo` (image file)

**Response (`200 OK`) — Match(es) Found**

```json
{
  "status": "ok",
  "candidates": [
    {
      "id": "1",
      "brand": "Example Brand 500",
      "salt": "Example Salt",
      "strength": "500mg",
      "form": "Tablet"
    }
  ]
}
```

**Response (`200 OK`) — Unreadable / Unsure / Not Found**

```json
{
  "status": "not_found",
  "candidates": []
}
```

---

## 4. Confirmed Result & Savings

### `GET /result/{id}?tablets_per_month=30`

Fetch the confirmed medicine details, exact Jan Aushadhi generic match (matching `salt`, `strength`, and `form`), per-tablet/monthly savings, Kannada audio URL (when available), and safety warning.

**Path Parameters**

| Name | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `id` | `string` | Yes | Candidate `id` selected/confirmed by the user |

**Query Parameters**

| Name | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `tablets_per_month` | `integer` | No | `30` | Monthly tablet/unit count used to calculate `monthly_saving` |

**Response (`200 OK`) — Exact Generic Found**

```json
{
  "status": "ok",
  "brand": "Example Brand 500",
  "salt": "Example Salt",
  "strength": "500mg",
  "form": "Tablet",
  "brand_price_per_tablet": 2.00,
  "generic_price_per_tablet": 0.50,
  "saving_per_tablet": 1.50,
  "monthly_saving": 45.00,
  "audio_url": "/audio/1.mp3",
  "warning": "Ask a doctor or pharmacist before switching"
}
```

- `audio_url` is a backend-relative path (e.g. `"/audio/<id>.mp3"`) when the Kannada recording exists, or `null` when missing. When non-null, prefix with the backend base URL (e.g. `http://localhost:8000/audio/1.mp3`).

**Response (`200 OK`) — No Exact Generic Match (or Unknown ID)**

When no exact generic matches `salt`, `strength`, and `form` (or the `id` is unknown), `status` is `"not_found"` and all price fields (and `audio_url`) are `null`:

```json
{
  "status": "not_found",
  "brand": "Example Brand 500",
  "salt": "Example Salt",
  "strength": "500mg",
  "form": "Tablet",
  "brand_price_per_tablet": null,
  "generic_price_per_tablet": null,
  "saving_per_tablet": null,
  "monthly_saving": null,
  "audio_url": null,
  "warning": "Ask a doctor or pharmacist before switching"
}
```

*(If `id` itself does not exist, `brand`, `salt`, `strength`, and `form` are also `null`.)*

---

## Frontend Integration Notes

1. **Always require user confirmation**: Present the `candidates` list from `/search` or `/scan` and only call `/result/{id}` after the user confirms a candidate.
2. **Handle `status: "not_found"` gracefully**: Show a clear message without guessing or displaying prices.
3. **Handle `audio_url: null`**: Display the result text normally without requiring audio playback.
4. **Always display `warning`**: Show `"Ask a doctor or pharmacist before switching"` on the result screen.
