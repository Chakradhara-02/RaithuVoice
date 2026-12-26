from contextlib import closing, contextmanager
import sqlite3

import httpx
from fastapi import APIRouter, HTTPException
from sarvamai.core.api_error import ApiError

from backend.database import connect
from backend.models.chat import ChatRequest, ChatResponse
from backend.models.agriculture import AgriculturalAdvice
from backend.routes.transcription import router as transcription_router
from backend.routes.sarvam_errors import sarvam_rate_limit
from backend.services.sarvam_chat import EmptyChatReply, generate_advice, generate_reply
from backend.services.sarvam_client import SarvamNotConfigured

router = APIRouter()
router.include_router(transcription_router)


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readiness")
def readiness() -> dict[str, str]:
    try:
        with closing(connect()) as db:
            db.execute("SELECT owner FROM workspaces LIMIT 1").fetchone()
    except sqlite3.Error:
        raise HTTPException(503, "Database is unavailable.") from None
    return {"status": "ready"}


@router.post("/chat")
def chat(request: ChatRequest) -> ChatResponse:
    return ChatResponse(reply=chat_reply(request.message))


def chat_reply(message: str) -> str:
    with chat_errors():
        return generate_reply(message)


def farm_advice(message: str, profile: dict | None, context: list[str], language: str = "te-IN") -> AgriculturalAdvice:
    with chat_errors():
        return generate_advice(message, profile, context, language)


@contextmanager
def chat_errors():
    try:
        yield
    except SarvamNotConfigured:
        raise HTTPException(503, "Chat is unavailable. Set SARVAM_API_KEY on the server.") from None
    except httpx.TimeoutException:
        raise HTTPException(504, "Sarvam did not respond in time. Please retry.") from None
    except (httpx.RequestError, EmptyChatReply):
        raise HTTPException(502, "Could not get a reply from Sarvam.") from None
    except ApiError as error:
        if error.status_code == 429:
            raise sarvam_rate_limit(error) from None
        if error.status_code == 402:
            raise HTTPException(503, "The server's Sarvam account is out of credits.") from None
        if error.status_code in (401, 403):
            raise HTTPException(503, "Sarvam rejected the server's credentials.") from None
        raise HTTPException(502, "Sarvam could not complete the chat request.") from None
