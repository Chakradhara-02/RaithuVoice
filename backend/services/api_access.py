import hashlib
import hmac
import os
import re
import sqlite3
import time
from ipaddress import ip_address

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from backend.database import connect
from backend.http_errors import error_body
from backend.routes.farm import request_owner
from backend.settings import API_V1

AI_UNITS = {
    "/api/chat": 1, "/api/transcribe": 1, "/api/speak": 1, "/api/voice-chat": 3,
    "/api/farm/assistant/turn": 3, "/api/farm/assistant/voice": 4,
    "/api/farm/receipt-scans": 1, "/api/farm/crop-assessment": 2,
}
AI_DYNAMIC = (
    (re.compile(r"/api/farm/assistant/actions/[a-f0-9]{32}/decision"), "POST", 1),
    (re.compile(r"/api/farm/seasons/\d+/budget/summary"), "POST", 2),
    (re.compile(r"/api/farm/receipt-scans/[a-f0-9]{32}"), "GET", 2),
)
ENROLLMENT = {"/api/farm/session", "/api/farm/ai-access", "/api/auth/mobile/sessions"}
DAY = 86400


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def enrollment_digest() -> str | None:
    code = os.getenv("RAITHUVOICE_AI_ACCESS_CODE", "").strip()
    return digest(code) if 24 <= len(code) <= 128 else None


def local_access(request: Request) -> bool:
    if os.getenv("RAITHUVOICE_LOCAL_AI") != "1" or not request.client:
        return False
    try:
        local_peer = ip_address(request.client.host).is_loopback
    except ValueError:
        return False
    allowed = {"127.0.0.1", "localhost", "::1"}
    # Check both forwarded and direct hosts so a local reverse proxy does not open the pool to public traffic.
    forwarded_host = request.headers.get("x-forwarded-host")
    if forwarded_host:
        host = forwarded_host.split(":")[0] if not forwarded_host.startswith("[") else forwarded_host.split("]")[0][1:]
        if host not in allowed:
            return False
    return local_peer and request.url.hostname in allowed


def has_ai_access(db, owner, request: Request) -> bool:
    if local_access(request):
        return True
    expected = enrollment_digest()
    if not expected:
        return False
    row = db.execute("SELECT code_digest FROM ai_access_grants WHERE owner=?", (owner,)).fetchone()
    return bool(row and hmac.compare_digest(row[0], expected))


def assign_access(db, owner: str, code: str) -> None:
    expected = enrollment_digest()
    if not expected:
        raise HTTPException(503, "AI enrollment is disabled on this server.")
    if not hmac.compare_digest(digest(code), expected):
        raise HTTPException(403, "That AI access code is invalid.")
    db.execute(
        """INSERT INTO ai_access_grants(owner,code_digest) VALUES (?,?)
           ON CONFLICT(owner) DO UPDATE SET code_digest=excluded.code_digest""",
        (owner, expected),
    )


def cloud_units(method: str, path: str) -> int:
    if method == "POST" and path in AI_UNITS:
        return AI_UNITS[path]
    return next((weight for pattern, verb, weight in AI_DYNAMIC if method == verb and pattern.fullmatch(path)), 0)


def configured_limit(name, fallback):
    try:
        value = int(os.getenv(name, str(fallback)))
        if value < 1:
            raise ValueError
        return value
    except ValueError:
        raise HTTPException(503, "API limits are not configured correctly.") from None


def consume(db, buckets, now):
    db.execute("BEGIN IMMEDIATE")
    entries = [(key, now - now % period + period, limit, units) for key, period, limit, units in buckets]
    for key, end, limit, units in entries:
        value = db.execute("SELECT units FROM api_quota WHERE quota_key=? AND expires_at=?", (key, end)).fetchone()
        if (value[0] if value else 0) + units > limit:
            raise HTTPException(429, "Request limit reached. Try again later.", headers={"Retry-After": str(end - now)})
    db.execute("DELETE FROM api_quota WHERE expires_at<=?", (now,))
    db.executemany(
        """INSERT INTO api_quota(quota_key,expires_at,units) VALUES (?,?,?)
           ON CONFLICT(quota_key,expires_at) DO UPDATE SET units=units+excluded.units""",
        [(key, end, units) for key, end, _, units in entries],
    )
    db.commit()


def authorize_request(request: Request, path: str):
    units = cloud_units(request.method, path)
    now = int(time.time())
    peer = digest(request.client.host if request.client else "unknown")
    db = connect()
    try:
        # Bound enrollment and unauthenticated traffic separately from the user's normal quota.
        enrollment = request.method == "POST" and path in ENROLLMENT
        anonymous = ("ip:" + peer, 60, configured_limit("RAITHUVOICE_ANONYMOUS_PER_MINUTE", 60), 1)
        try:
            owner = request_owner(request, db)
        except HTTPException:
            consume(db, [anonymous], now)
            raise
        buckets = []
        if enrollment or not owner:
            buckets.append(anonymous)
        if owner:
            buckets.append(("account:" + owner, 60, configured_limit("RAITHUVOICE_REQUESTS_PER_MINUTE", 180), 1))
        if units:
            if not owner:
                consume(db, buckets, now)
                raise HTTPException(401, "Open a farm session before using AI.")
            if not has_ai_access(db, owner, request):
                consume(db, buckets, now)
                raise HTTPException(403, "AI access is required. Open Farm profile to enter an access code.")
            buckets.extend([
                ("ai-minute:" + owner, 60, configured_limit("RAITHUVOICE_AI_UNITS_PER_MINUTE", 60), units),
                ("ai-day:" + owner, DAY, configured_limit("RAITHUVOICE_AI_UNITS_PER_DAY", 360), units),
                ("ai-global", DAY, configured_limit("RAITHUVOICE_AI_GLOBAL_UNITS_PER_DAY", 3600), units),
            ])
        if buckets:
            consume(db, buckets, now)
    except sqlite3.Error:
        # Fail closed if a quota cannot be checked and persisted.
        raise HTTPException(503, "Could not check request limits. Try again shortly.", headers={"Retry-After": "2"}) from None
    finally:
        db.close()


class APIAccess:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        actual = scope.get("path", "").rstrip("/")
        if scope["type"] != "http" or scope["method"] == "OPTIONS" or not actual.startswith("/api/"):
            await self.app(scope, receive, send)
            return
        path = "/api" + actual[len(API_V1):] if actual.startswith(API_V1 + "/") else actual
        if path in {"/api/health", "/api/readiness"}:
            await self.app(scope, receive, send)
            return
        try:
            await run_in_threadpool(authorize_request, Request(scope), path)
        except HTTPException as error:
            response = JSONResponse(error_body(actual, error.status_code, error.detail, scope.get("state", {}).get("request_id")),
                                    status_code=error.status_code, headers=error.headers)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
