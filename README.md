# DawaSetu

24-hour hackathon prototype: photograph or search a printed medicine strip, confirm the medicine, view the matching Jan Aushadhi generic and savings, hear the result in Kannada or Hindi, check expiry warnings, combine monthly savings, share on WhatsApp, and locate nearby Jan Aushadhi Kendras.

## Repository Layout

- `backend/` — FastAPI backend (CSV-backed, no database, no login)
  - `main.py` — FastAPI endpoints (`/health`, `/search`, `/scan`, `/result/{id}`, `/savings-total`, `/kendras`, `/expiry-check`, `/audio/...`)
  - `data_loader.py` — Strict CSV loader rejecting missing/invalid values
  - `matcher.py` — Exact `(salt, strength, form)` matching, Decimal savings calculations, expiry checks, and Kannada/Hindi display text
  - `scanner.py` — Strip & prescription image validation, Gemini Vision strip reader (`brand`, `strength`, optional `expiry_date`), and local Tesseract OCR prescription scanner (`POST /scan-prescription`)
  - `brands.csv`, `generics.csv`, `kendras.csv` — Medicine & Kendra CSV catalogs
  - `audio/` — Kannada (`<id>.mp3`) and Hindi (`hi/<id>.mp3`) speaker-verified audio directory
- `frontend/` — React + Vite + Tailwind UI connected to the Stitch design & backend API
  - `index.html`, `tailwind.config.js`, `src/i18n.js` — Stitch design tokens + English (`EN`) and Kannada (`ಕನ್ನಡ`) UI dictionaries
  - `src/api.js` — Backend HTTP client (`VITE_API_BASE_URL`, defaulting to `http://localhost:8000`)
  - `src/components/` — `HomeScan`, `ConfirmMedicine`, `MedicineGuide`, `NotFound`, `KendraList`, `SavingsModal`
- `API.md` — Full backend API contract for frontend integration

## Backend Setup & Run Commands

### 1. Environment Variables (`backend/.env`)

Copy `backend/.env.example` to `backend/.env` and set your `GEMINI_API_KEY` (never commit `backend/.env` to git):

```powershell
Copy-Item backend\.env.example backend\.env
```

### 2. Install & Run (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Install & Run (macOS / Linux)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## Run Tests

From repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest -v backend\tests
```

## Quick Verification

- Health check: `http://localhost:8000/health` -> `{"status":"ok"}`
- Typed search: `http://localhost:8000/search?q=Dolo%20650`
- Confirmed result: `http://localhost:8000/result/1?tablets_per_month=30`
- Interactive Swagger docs: `http://localhost:8000/docs`

## Frontend Setup & Run Commands

In `npm run dev` mode, Vite automatically proxies `/api/*` requests to the backend at `http://127.0.0.1:8000` (no `.env` file needed for local development). Copy `frontend/.env.example` to `frontend/.env` only if you want to point standalone builds to a custom backend URL.

```powershell
cd frontend
npm install
npm run dev
```

Production build check:

```powershell
cd frontend
npm run build
```

Open `http://127.0.0.1:5173` (or `http://localhost:5173`) in your browser while the backend is running on port `8000`.

## Free Deployment (Backend on Hugging Face Docker Spaces + Frontend on Vercel)

### 1. Deploy Backend on Hugging Face Docker Spaces
1. Create a new Space on Hugging Face (`sdk: Docker`, Blank template, Public or Private).
2. In your Space settings (**Variables and secrets**), add a Secret:
   - `GEMINI_API_KEY` = your Gemini API key
   - *(Optional)* `ALLOWED_ORIGINS` = comma-separated custom frontend domains (`https://*.vercel.app` and `localhost` are allowed automatically)
3. Push this repository (uses root [Dockerfile](Dockerfile) and [.dockerignore](.dockerignore)) or push the `backend/` folder contents (uses [backend/Dockerfile](backend/Dockerfile) and [backend/.dockerignore](backend/.dockerignore)) to your Space. Ensure your Space `README.md` header includes:
   ```yaml
   sdk: docker
   app_port: 7860
   ```
4. Once built, copy your Space's direct container URL (format: `https://<hf-username>-<space-name>.hf.space` — verify `/health` returns `{"status":"ok"}`).

### 2. Deploy Frontend on Vercel
1. Import `vkvarun719/Dawasetu` in Vercel.
2. Set **Root Directory** to `frontend` (Framework Preset: **Vite**, Build Command: `npm run build`, Output Directory: `dist`; [frontend/vercel.json](frontend/vercel.json) is included for SPA rewrites).
3. Under **Environment Variables**, add:
   - `VITE_API_BASE_URL` = `https://<hf-username>-<space-name>.hf.space` *(no trailing slash)*
4. Deploy — your Vercel site (`https://<project>.vercel.app`) is live and connected.


## Stock + delivery demo
Run backend (`uvicorn main:app --port 8000`) and frontend (`npm run dev -- --port 5173`) to auto-seed `backend/stock.db`.
Open any matched medicine to view live **Nearby stock** (polls every 3 s) and reserve for simulated delivery with OTP + timeline tracking.
If the nearest Kendra is out of stock or > 5 km away, use **Get it fast** to reserve at the next stocked Kendra or search Blinkit, Zepto, or Swiggy Instamart.
Visit `http://127.0.0.1:5173/kendra` in a second tab to adjust Kendra stock with `+`/`-` and watch the patient view update live.
