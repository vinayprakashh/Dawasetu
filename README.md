# DawaSetu

24-hour hackathon prototype: photograph or search a printed medicine strip, confirm the medicine, view the matching Jan Aushadhi generic and savings, and hear the result in Kannada.

## Repository Layout

- `backend/` — FastAPI backend (CSV-backed, no database, no login)
- `frontend/` — Frontend UI (Stitch export, to be connected in a later step)
- `API.md` — Backend API contract for frontend integration

## Backend Setup & Run Commands

### Windows (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### macOS / Linux

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## Verify Setup

Once the server is running, check the health endpoint:

```bash
curl http://localhost:8000/health
```

Expected response:

```json
{"status":"ok"}
```

Interactive API docs are also available at `http://localhost:8000/docs`.
