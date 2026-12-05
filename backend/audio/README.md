# DawaSetu Audio Recordings

Place human-verified audio recordings here using the brand `id` from `backend/brands.csv`:

- **Kannada (default):** `backend/audio/<id>.mp3` (served at `/audio/<id>.mp3`)
- **Hindi (optional second language):** `backend/audio/hi/<id>.mp3` (served at `/audio/hi/<id>.mp3`)

`GET /result/{id}` sets `audio_url` **only when the matching `.mp3` file exists on disk**; otherwise `audio_url` is `null` and the frontend displays text only.

## Important Verification Rule

- Every Kannada recording must be checked by a Kannada speaker before demoing.
- Every spoken rupee amount in the recording must match the exact amounts computed by `/result/{id}` for the displayed `tablets_per_month` (and `brands.csv` / `generics.csv` prices).
