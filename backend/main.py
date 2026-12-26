from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from backend.http_errors import RequestLog, http_error, unexpected_error, validation_error
from backend.settings import API_V1, PRODUCTION, cors_origins, validate_production
from backend.monitoring import configure_monitoring, flush_monitoring
from backend.routes.api import router
from backend.routes.ai_access import router as ai_access_router
from backend.routes.assistant import router as assistant_router
from backend.database import initialize_database
from backend.request_limits import RequestLimits
from backend.routes.farm import router as farm_router
from backend.routes.devices import router as devices_router
from backend.routes.management import router as management_router
from backend.routes.bookkeeping import router as bookkeeping_router
from backend.routes.crop_assessment import router as crop_assessment_router
from backend.routes.profitability import router as profitability_router
from backend.routes.speech import router as speech_router
from backend.services.api_access import APIAccess

@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_production()
    configure_monitoring()
    initialize_database()
    try:
        yield
    finally:
        flush_monitoring()


app = FastAPI(
    title="RaithuVoice", version="1.0.0", lifespan=lifespan,
    docs_url=None if PRODUCTION else "/docs",
    redoc_url=None if PRODUCTION else "/redoc",
    openapi_url=None if PRODUCTION else "/openapi.json",
)
app.add_exception_handler(HTTPException, http_error)
app.add_exception_handler(RequestValidationError, validation_error)
app.add_exception_handler(Exception, unexpected_error)
app.add_middleware(APIAccess)
app.add_middleware(RequestLimits)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
    expose_headers=["Retry-After", "X-Request-ID"],
)
app.add_middleware(RequestLog)
for routes in (router, speech_router, farm_router, management_router, profitability_router, assistant_router,
               bookkeeping_router, crop_assessment_router, ai_access_router):
    app.include_router(routes, prefix="/api")
    app.include_router(routes, prefix=API_V1)
app.include_router(devices_router, prefix=API_V1)
