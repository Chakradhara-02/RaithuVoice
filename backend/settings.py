import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", interpolate=False)

API_V1 = "/api/v1"


def cors_origins() -> list[str]:
    defaults = ",".join(f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (3000, 5173))
    return [origin.strip() for origin in os.getenv("CORS_ORIGINS", defaults).split(",") if origin.strip()]

PRODUCTION = os.getenv("RAITHUVOICE_ENV") == "production"


def validate_production() -> None:
    if not PRODUCTION:
        return
    if os.getenv("FARM_SECURE_COOKIE") != "1" or os.getenv("RAITHUVOICE_LOCAL_AI") == "1":
        raise RuntimeError("Production requires secure cookies and disabled local AI access.")
    if not os.getenv("SARVAM_API_KEY", "").strip():
        raise RuntimeError("SARVAM_API_KEY must be set on the backend.")
    if not 24 <= len(os.getenv("RAITHUVOICE_AI_ACCESS_CODE", "").strip()) <= 128:
        raise RuntimeError("Set a private AI enrollment code of 24 to 128 characters.")
    db = Path(os.getenv("RAITHUVOICE_DB_PATH", ""))
    if not db.is_absolute() or not db.parent.is_dir():
        raise RuntimeError("Set RAITHUVOICE_DB_PATH inside the existing production data volume.")
