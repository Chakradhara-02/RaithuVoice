import hashlib
import re
import sqlite3
import time

from fastapi import HTTPException, Request

DEVICE_SCHEMA = """
CREATE TABLE mobile_pairings (
    digest TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES workspaces(owner) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
) STRICT;
CREATE INDEX mobile_pairing_expiry ON mobile_pairings(expires_at);
CREATE TABLE mobile_sessions (
    digest TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES workspaces(owner) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
) STRICT;
CREATE INDEX mobile_session_expiry ON mobile_sessions(expires_at);
"""
TOKEN_PATTERN = r"[A-Za-z0-9_-]{43}"


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization")
    if header is None:
        return None
    match = re.fullmatch(rf"Bearer ({TOKEN_PATTERN})", header, flags=re.I)
    if not match:
        raise HTTPException(401, "Invalid mobile session.", headers={"WWW-Authenticate": "Bearer"})
    return match[1]


def mobile_owner(db: sqlite3.Connection, token: str) -> str:
    row = db.execute("SELECT owner FROM mobile_sessions WHERE digest=? AND expires_at>?",
                     (digest(token), int(time.time()))).fetchone()
    if row is None:
        raise HTTPException(401, "Mobile session expired or revoked.", headers={"WWW-Authenticate": "Bearer"})
    return row[0]
