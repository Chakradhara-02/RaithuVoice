import json
import logging
import time
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from backend.settings import API_V1
from backend.monitoring import observe_server_error

logger = logging.getLogger("uvicorn.error")


def error_body(path, status, detail, request_id=None):
    if path.startswith(API_V1 + "/"):
        return {"error": {"status": status, "detail": detail, "request_id": request_id}}
    return {"detail": detail}


async def http_error(request: Request, error: HTTPException):
    return JSONResponse(error_body(request.url.path, error.status_code, error.detail,
                                   getattr(request.state, "request_id", None)),
                        status_code=error.status_code, headers=error.headers)


async def validation_error(request: Request, error: RequestValidationError):
    details = [{key: entry[key] for key in ("loc", "msg", "type")} for entry in error.errors()]
    return JSONResponse(error_body(request.url.path, 422, details, getattr(request.state, "request_id", None)),
                        status_code=422)


async def unexpected_error(request: Request, error: Exception):
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        error_body(request.url.path, 500, "The server could not complete this request.", request_id),
        status_code=500, headers={"X-Request-ID": request_id or "", "Cache-Control": "private, no-store"},
    )


class RequestLog:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status = 500

        async def track(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-request-id", request_id.encode("ascii"))]
                if scope["path"].startswith("/api/") and not any(name.lower() == b"cache-control" for name, _ in message["headers"]):
                    message["headers"].append((b"cache-control", b"private, no-store"))
            await send(message)

        try:
            await self.app(scope, receive, track)
        finally:
            route = getattr(scope.get("route"), "path", None)
            if status >= 500:
                observe_server_error(scope["method"], route, status, request_id)
            logger.info(json.dumps({"event": "api_request", "request_id": request_id,
                                    "method": scope["method"], "route": route,
                                    "status": status, "duration_ms": round((time.perf_counter() - started) * 1000)}))
