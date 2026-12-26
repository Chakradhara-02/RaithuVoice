import json
import time
from hashlib import sha256
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Path, Query, Request, Response, UploadFile
from sarvamai.core.api_error import ApiError

from backend.models.assistant import AssistantAnswer, ReplyLanguage
from backend.models.bookkeeping import BudgetLimit, ConfirmReceipt
from backend.routes.assistant import owned_farm, spoken
from backend.routes.farm import RecordID, Records
from backend.routes.sarvam_errors import sarvam_rate_limit
from backend.services.budgeting import INSIGHTS, budget_explanation, budget_report, set_limit
from backend.services.farm_assistant import rupees
from backend.services.receipt_scanning import (
    FORMATS, MAX_RECEIPT_BYTES, confirm_scan, document_result, file_type, submit_document,
)
from backend.services.sarvam_client import SarvamNotConfigured

router = APIRouter(prefix="/farm", tags=["budgeting and receipt scans"])
ScanID = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
DRAFT_TTL = 24 * 3600


@router.get("/seasons/{season_id}/budget")
def view_budget(season_id: RecordID, records: Records):
    return budget_report(records, season_id)


@router.put("/seasons/{season_id}/budget")
def save_budget(season_id: RecordID, body: BudgetLimit, records: Records):
    set_limit(records, season_id, body)
    return budget_report(records, season_id)


@router.post("/seasons/{season_id}/budget/summary")
def summarize_budget(season_id: RecordID, response: Response, request: Request, language: ReplyLanguage = "te-IN"):
    with owned_farm(request) as records:
        report = budget_report(records, season_id)
    te = language == "te-IN"
    spent = rupees(report["total"]["spent_paise"])
    balance = report["total"]["remaining_paise"]
    text = f"నమోదైన ఖర్చు {spent} రూపాయలు." if te else f"Recorded spending is {spent} rupees."
    if balance is not None:
        amount = rupees(abs(balance))
        if balance < 0:
            text += f" బడ్జెట్ కంటే {amount} రూపాయలు ఎక్కువ." if te else f" Spending is {amount} rupees over budget."
        else:
            text += f" బడ్జెట్‌లో {amount} రూపాయలు మిగిలాయి." if te else f" The remaining budget is {amount} rupees."
    else:
        text += " మొత్తం బడ్జెట్ ఇంకా లేదు." if te else " No total budget is set."
    try:
        explanation = budget_explanation(report, language)
    except (SarvamNotConfigured, ApiError, httpx.RequestError):
        explanation = INSIGHTS["review"][te]
    return spoken(AssistantAnswer(kind="reply", reply=text + " " + explanation, reply_language=language), response)


def read_scan(records, scan_id, *, attachment=False):
    fields = "id,mime,digest,draft,job_id,confirmed,created_at"
    if attachment:
        fields += ",attachment"
    row = records.db.execute(
        f"SELECT {fields} FROM receipt_scans WHERE farm_id=? AND id=?", (records._farm_id(), scan_id),
    ).fetchone()
    if not row or (not row["confirmed"] and row["created_at"] < int(time.time()) - DRAFT_TTL):
        raise HTTPException(404, "Receipt not found or its draft has expired.")
    return dict(row)


def provider(call, *args):
    try:
        return call(*args)
    except SarvamNotConfigured:
        raise HTTPException(503, "Configure a server-side Sarvam key with Document AI access.") from None
    except httpx.TimeoutException:
        raise HTTPException(504, "Document AI timed out. Try again.") from None
    except httpx.RequestError:
        raise HTTPException(502, "Document AI is currently unreachable.") from None
    except ApiError as error:
        if error.status_code == 429:
            raise sarvam_rate_limit(error) from None
        if error.status_code in (401, 402, 403, 404):
            raise HTTPException(503, "Document AI is unavailable for the server's Sarvam account.") from None
        if error.status_code in (400, 413, 415, 422):
            raise HTTPException(422, "Document AI could not read that file. Try a clear image or a single receipt PDF.") from None
        raise HTTPException(502, "Document AI could not process the receipt.") from None


@router.post("/receipt-scans", status_code=202)
def start_scan(request: Request, response: Response, file: Annotated[UploadFile, File()],
               language: Annotated[ReplyLanguage, Form()] = "te-IN"):
    data = file.file.read(MAX_RECEIPT_BYTES + 1)
    if len(data) > MAX_RECEIPT_BYTES:
        raise HTTPException(413, "Receipts must be at most 8 MiB.")
    mime = file_type(data)
    if not mime:
        raise HTTPException(415, "Upload a JPG, PNG, or PDF receipt.")
    digest = sha256(data).hexdigest()
    response.headers["Cache-Control"] = "no-store"
    with owned_farm(request, write=True) as records:
        farm = records._require_farm()
        cutoff = int(time.time()) - DRAFT_TTL
        records.db.execute("DELETE FROM receipt_scans WHERE farm_id=? AND created_at<? AND confirmed IS NULL", (farm, cutoff))
        row = records.db.execute("SELECT id FROM receipt_scans WHERE farm_id=? AND digest=?", (farm, digest)).fetchone()
        if row:
            return {"id": row["id"]}
        count = records.db.execute("SELECT count(*) FROM receipt_scans WHERE farm_id=? AND confirmed IS NULL", (farm,)).fetchone()[0]
        if count >= 10:
            raise HTTPException(409, "Finish or discard an existing draft before uploading more receipts.")
        key = sha256(f"{records.owner}:{digest}:{int(time.time()) // DRAFT_TTL}".encode()).hexdigest()
    job = provider(submit_document, data, mime, language, key)
    with owned_farm(request, write=True) as records:
        farm = records._require_farm()
        row = records.db.execute(
            """INSERT INTO receipt_scans(id,farm_id,digest,mime,attachment,job_id,created_at)
               VALUES (?,?,?,?,?,?,?) ON CONFLICT(farm_id,digest) DO UPDATE SET digest=excluded.digest RETURNING id""",
            (uuid4().hex, farm, digest, mime, data, job, int(time.time())),
        ).fetchone()
        return {"id": row["id"]}


@router.get("/receipt-scans/{scan_id}")
def inspect_scan(scan_id: ScanID, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with owned_farm(request) as records:
        scan = read_scan(records, scan_id)
    if scan["confirmed"]:
        return {"state": "confirmed", "saved": json.loads(scan["confirmed"])}
    if scan["draft"]:
        return {"state": "review", **json.loads(scan["draft"])}
    result = provider(document_result, scan["job_id"])
    if result is None:
        return {"state": "scanning"}
    with owned_farm(request, write=True) as records:
        read_scan(records, scan_id)
        records.db.execute("UPDATE receipt_scans SET draft=? WHERE farm_id=? AND id=? AND draft IS NULL",
                           (json.dumps(result, ensure_ascii=False), records._farm_id(), scan_id))
    return {"state": "review", **result}


@router.post("/receipt-scans/{scan_id}/confirm")
def record_scan(scan_id: ScanID, body: ConfirmReceipt, records: Records):
    return confirm_scan(records, read_scan(records, scan_id), body)


@router.delete("/receipt-scans/{scan_id}", status_code=204)
def discard_scan(scan_id: ScanID, records: Records):
    scan = read_scan(records, scan_id)
    if scan["confirmed"]:
        raise HTTPException(409, "The receipt is attached to an expense.")
    records.db.execute("DELETE FROM receipt_scans WHERE farm_id=? AND id=?", (records._farm_id(), scan_id))


@router.get("/receipt-scans/{scan_id}/attachment")
def download_scan(scan_id: ScanID, records: Records):
    scan = read_scan(records, scan_id, attachment=True)
    return Response(scan["attachment"], media_type=scan["mime"], headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox",
        "Content-Disposition": 'attachment; filename="receipt.' + FORMATS[scan["mime"]] + '"',
    })


@router.get("/receipt-scans")
def list_scans(records: Records, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    return [{"id": row["id"], "saved": json.loads(row["confirmed"]) if row["confirmed"] else None}
            for row in records.db.execute(
                """SELECT id,confirmed FROM receipt_scans WHERE farm_id=? AND (confirmed IS NOT NULL OR created_at>=?)
                   ORDER BY created_at DESC LIMIT ?""", (records._farm_id(), int(time.time()) - DRAFT_TTL, limit),
            )]
