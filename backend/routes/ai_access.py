from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import StringConstraints

from backend.models.farm import InputModel
from backend.routes.farm import Records
from backend.services.api_access import assign_access, has_ai_access

router = APIRouter(prefix="/farm")


class AccessCode(InputModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=24, max_length=128)]


@router.get("/ai-access")
def access_status(request: Request, records: Records):
    return {"enabled": has_ai_access(records.db, records.owner, request)}


@router.post("/ai-access")
def activate_access(body: AccessCode, records: Records):
    assign_access(records.db, records.owner, body.code)
    return {"enabled": True}
