import secrets
import time
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from backend.device_auth import TOKEN_PATTERN, bearer_token, digest, mobile_owner
from backend.models.farm import InputModel
from backend.routes.farm import API_COOKIE, Database, existing_owner

router = APIRouter(prefix="/auth/mobile", tags=["mobile authentication"])
PAIRING_SECONDS = 300
SESSION_SECONDS = 30 * 86400


class PairCode(InputModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=f"^{TOKEN_PATTERN}$")]


class Pairing(BaseModel):
    code: str
    expires_in: int


class DeviceSession(BaseModel):
    access_token: str
    expires_in: int


@router.post("/pairings", response_model=Pairing, status_code=201)
def create_pairing(request: Request, response: Response, db: Database):
    owner = existing_owner(db, request.cookies.get(API_COOKIE))
    if not owner:
        raise HTTPException(401, "Open your farm in the web app first.")
    now = int(time.time())
    db.execute("DELETE FROM mobile_pairings WHERE expires_at<=? OR owner=?", (now, owner))
    code = secrets.token_urlsafe(32)
    db.execute("INSERT INTO mobile_pairings VALUES (?, ?, ?)", (digest(code), owner, now + PAIRING_SECONDS))
    response.headers["Cache-Control"] = "no-store"
    return Pairing(code=code, expires_in=PAIRING_SECONDS)


@router.post("/sessions", response_model=DeviceSession, status_code=201)
def exchange_pairing(body: PairCode, response: Response, db: Database):
    now = int(time.time())
    owner = db.execute(
        "DELETE FROM mobile_pairings WHERE digest=? AND expires_at>? RETURNING owner",
        (digest(body.code), now),
    ).fetchone()
    if owner is None:
        raise HTTPException(401, "Pairing code expired or already used.")
    db.execute("DELETE FROM mobile_sessions WHERE expires_at<=?", (now,))
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO mobile_sessions VALUES (?, ?, ?)", (digest(token), owner[0], now + SESSION_SECONDS))
    response.headers["Cache-Control"] = "no-store"
    return DeviceSession(access_token=token, expires_in=SESSION_SECONDS)


@router.delete("/sessions/current", status_code=204)
def revoke_session(request: Request, db: Database):
    token = bearer_token(request)
    if not token:
        raise HTTPException(401, "A mobile session is required.")
    mobile_owner(db, token)
    db.execute("DELETE FROM mobile_sessions WHERE digest=?", (digest(token),))
