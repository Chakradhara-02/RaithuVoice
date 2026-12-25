import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routes.api import router
from backend.routes.assistant import router as assistant_router
from backend.database import initialize_database
from backend.request_limits import RequestLimits
from backend.routes.farm import router as farm_router
from backend.routes.profitability import router as profitability_router
from backend.routes.speech import router as speech_router

load_dotenv(Path(__file__).resolve().parents[1] / ".env", interpolate=False)

default_origins = ",".join(
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (3000, 5173)
)
origins = os.getenv("CORS_ORIGINS", default_origins)

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="RaithuVoice", lifespan=lifespan)
app.add_middleware(RequestLimits)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in origins.split(",") if origin.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    expose_headers=["Retry-After"],
)
app.include_router(router, prefix="/api")
app.include_router(speech_router, prefix="/api")
app.include_router(farm_router, prefix="/api")
app.include_router(profitability_router, prefix="/api")
app.include_router(assistant_router, prefix="/api")
