from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="DawaSetu API",
    description="Backend API for DawaSetu medicine strip lookup and Jan Aushadhi generic comparison.",
    version="0.1.0",
)

# Allow local development frontends (Vite / Stitch preview / React dev servers).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    """Return service health status for local connectivity checks."""
    return {"status": "ok"}
