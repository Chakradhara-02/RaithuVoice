import hashlib
import os
import re
import secrets
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Path, Query, Request, Response

from backend.database import connect
from backend.models.farm import (
    Category, CropSeason, ExpenseInput, ExpenseRecord, ExpenseSummary,
    FarmProfile, FarmWorkspace, SavedSeason,
)
from backend.services.farm_records import FarmRecords, MissingRecord, RecordConflict

router = APIRouter(prefix="/farm")
SESSION_COOKIE = "rv_farm_session"
SESSION_SECONDS = 60 * 60 * 24 * 365
Session = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]
RecordID = Annotated[int, Path(gt=0, le=2**63 - 1)]
SeasonFilter = Annotated[int | None, Query(gt=0, le=2**63 - 1)]
CropFilter = Annotated[str | None, Query(min_length=1, max_length=80)]


def transaction(request: Request):
    db = connect()
    try:
        db.execute("BEGIN" if request.method == "GET" else "BEGIN IMMEDIATE")
        yield db
        db.commit()
    except MissingRecord as error:
        raise HTTPException(404, str(error)) from None
    except RecordConflict as error:
        raise HTTPException(409, str(error)) from None
    finally:
        db.close()


Database = Annotated[sqlite3.Connection, Depends(transaction, scope="function")]


def existing_owner(db: sqlite3.Connection, session: str | None) -> str | None:
    if not session or not re.fullmatch(r"[A-Za-z0-9_-]{43}", session):
        return None
    owner = hashlib.sha256(session.encode("ascii")).hexdigest()
    return owner if db.execute("SELECT 1 FROM workspaces WHERE owner = ?", (owner,)).fetchone() else None


def owned_records(db: Database, response: Response, session: Session = None) -> FarmRecords:
    owner = existing_owner(db, session)
    if not owner:
        raise HTTPException(401, "Open a private farm session first.")
    response.headers["Cache-Control"] = "no-store"
    return FarmRecords(db, owner)


Records = Annotated[FarmRecords, Depends(owned_records)]


@router.post("/session", status_code=204)
def start_session(request: Request, db: Database, session: Session = None) -> Response:
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    if not existing_owner(db, session):
        session = secrets.token_urlsafe(32)
        owner = hashlib.sha256(session.encode("ascii")).hexdigest()
        db.execute("INSERT INTO workspaces(owner) VALUES (?)", (owner,))
        response.set_cookie(
            SESSION_COOKIE, session, max_age=SESSION_SECONDS, path="/api/farm",
            httponly=True, samesite="strict",
            secure=request.url.scheme == "https" or os.getenv("FARM_SECURE_COOKIE") == "1",
        )
    return response


@router.get("/workspace", response_model=FarmWorkspace)
def workspace(records: Records):
    return {
        "profile": records.profile(),
        "seasons": records.seasons(),
        "expenses": records.expenses(),
        "summary": records.summary(),
    }


@router.get("/profile", response_model=FarmProfile | None)
def get_profile(records: Records):
    return records.profile()


@router.put("/profile", response_model=FarmProfile)
def save_profile(profile: FarmProfile, records: Records):
    return records.save_profile(profile)


@router.delete("/profile", status_code=204)
def delete_profile(records: Records):
    records.delete_profile()


@router.get("/seasons", response_model=list[SavedSeason])
def list_seasons(records: Records):
    return records.seasons()


@router.post("/seasons", response_model=SavedSeason, status_code=201)
def add_season(season: CropSeason, records: Records):
    return records.save_season(season)


@router.get("/seasons/{season_id}", response_model=SavedSeason)
def get_season(season_id: RecordID, records: Records):
    return records.season(season_id)


@router.put("/seasons/{season_id}", response_model=SavedSeason)
def edit_season(season_id: RecordID, season: CropSeason, records: Records):
    return records.save_season(season, season_id)


@router.delete("/seasons/{season_id}", status_code=204)
def delete_season(season_id: RecordID, records: Records):
    records.delete_season(season_id)


@router.get("/expenses", response_model=list[ExpenseRecord])
def list_expenses(
    records: Records, season_id: SeasonFilter = None,
    category: Category | None = None, crop: CropFilter = None,
):
    return records.expenses(season_id=season_id, category=category, crop=crop)


@router.get("/expenses/summary", response_model=ExpenseSummary)
def summarize_expenses(
    records: Records, season_id: SeasonFilter = None,
    category: Category | None = None, crop: CropFilter = None,
):
    return records.summary(season_id=season_id, category=category, crop=crop)


@router.post("/expenses", response_model=ExpenseRecord, status_code=201)
def add_expense(expense: ExpenseInput, records: Records):
    return records.save_expense(expense)


@router.get("/expenses/{expense_id}", response_model=ExpenseRecord)
def get_expense(expense_id: RecordID, records: Records):
    return records.expense(expense_id)


@router.put("/expenses/{expense_id}", response_model=ExpenseRecord)
def edit_expense(expense_id: RecordID, expense: ExpenseInput, records: Records):
    return records.save_expense(expense, expense_id)


@router.delete("/expenses/{expense_id}", status_code=204)
def delete_expense(expense_id: RecordID, records: Records):
    records.delete_expense(expense_id)
