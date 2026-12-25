import base64
from contextlib import contextmanager
from typing import Annotated

import httpx
from fastapi import APIRouter, Form, HTTPException, Path, Response
from pydantic import TypeAdapter, ValidationError
from sarvamai.core.api_error import ApiError

from backend.database import connect
from backend.models.assistant import ActionDecision, AssistantAnswer, AssistantTurn, Intent, Text
from backend.models.speech import MAX_SPEECH_CHARACTERS
from backend.routes.api import farm_advice
from backend.routes.farm import Session, existing_owner
from backend.routes.sarvam_errors import sarvam_rate_limit
from backend.routes.speech import speech_audio
from backend.routes.transcription import RawAudioCodec, RecordingUpload, transcribe_upload
from backend.services.farm_assistant import clarify, decide_action, prepare_answer
from backend.services.agricultural_guidance import direct_guidance
from backend.services.farm_records import FarmRecords, MissingRecord, RecordConflict
from backend.services.sarvam_client import SarvamNotConfigured
from backend.services.sarvam_intent import InvalidIntentOutput, extract_intent

router = APIRouter(prefix="/farm/assistant")
Context = Annotated[str, Form(max_length=22000)]
ActionID = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
CONTEXT_ADAPTER = TypeAdapter(Annotated[list[Text], Form(max_length=3)])


@contextmanager
def owned_farm(session: str | None, *, write: bool = False):
    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        owner = existing_owner(db, session)
        if owner is None:
            raise HTTPException(401, "Open a private farm session first.")
        yield FarmRecords(db, owner)
        db.commit()
    except MissingRecord as error:
        raise HTTPException(404, str(error)) from None
    except RecordConflict as error:
        raise HTTPException(409, str(error)) from None
    finally:
        db.close()


def spoken(answer: AssistantAnswer, response: Response) -> AssistantAnswer:
    response.headers["Cache-Control"] = "no-store"
    try:
        if len(answer.reply) > MAX_SPEECH_CHARACTERS:
            raise HTTPException(502, "Reply exceeds the speech limit.")
        answer.audio_base64 = base64.b64encode(speech_audio(answer.reply)).decode("ascii")
    except HTTPException:
        # A failed audio call must never repeat or undo a committed write.
        answer.audio_unavailable = True
    return answer


def answer_turn(turn: AssistantTurn, session: str | None) -> AssistantAnswer:
    direct = direct_guidance(turn.message)
    if direct:
        source_ids = {source.id for source in direct.sources}
        page = "/expenses" if "soil_health" in source_ids else "/profitability" if "farm_budget" in source_ids else None
        return AssistantAnswer(kind="advice", reply=direct.reply, sources=direct.sources, next_page=page)
    try:
        intent = extract_intent(turn)
    except InvalidIntentOutput:
        return clarify("మీ అభ్యర్థన స్పష్టంగా అర్థం కాలేదు. ఒక్క పని గురించి మళ్లీ చెప్పండి.")
    except SarvamNotConfigured:
        raise HTTPException(503, "The assistant is unavailable. Configure Sarvam on the server.") from None
    except httpx.TimeoutException:
        raise HTTPException(504, "Sarvam intent extraction timed out.") from None
    except httpx.RequestError:
        raise HTTPException(502, "Could not reach Sarvam for intent extraction.") from None
    except ApiError as error:
        if error.status_code == 429:
            raise sarvam_rate_limit(error) from None
        code = {402: 503, 401: 503, 403: 503}.get(error.status_code, 502)
        raise HTTPException(code, "Sarvam could not interpret the request. Try again.") from None
    if intent.action == Intent.general:
        with owned_farm(session) as records:
            profile = records.profile()
        advice = farm_advice(turn.message, profile, turn.context)
        return AssistantAnswer(kind="advice", reply=advice.reply, sources=advice.sources)
    with owned_farm(session, write=intent.action in (Intent.add_expense, Intent.update_farm)) as records:
        return prepare_answer(records, intent, turn)


@router.post("/turn")
def typed_turn(turn: AssistantTurn, response: Response, session: Session = None) -> AssistantAnswer:
    with owned_farm(session):
        pass
    answer = answer_turn(turn, session)
    answer.transcript = turn.message
    return spoken(answer, response)


@router.post("/voice")
def voice_turn(
    response: Response,
    file: RecordingUpload,
    input_audio_codec: RawAudioCodec = None,
    context: Context = "[]",
    session: Session = None,
) -> AssistantAnswer:
    with owned_farm(session):
        pass
    try:
        earlier = CONTEXT_ADAPTER.validate_json(context)
    except ValidationError:
        raise HTTPException(422, "Invalid clarification context.") from None
    transcription = transcribe_upload(file, input_audio_codec)
    text = transcription.transcript.strip()
    if not text:
        raise HTTPException(422, "No speech was transcribed. Try a clearer recording.")
    try:
        turn = AssistantTurn(message=text, context=earlier)
    except ValidationError:
        raise HTTPException(422, "The transcript was too long. Try a shorter request.") from None
    answer = answer_turn(turn, session)
    answer.transcript = text
    answer.language_code = transcription.language_code
    return spoken(answer, response)


@router.post("/actions/{action_id}/decision")
def action_decision(
    action_id: ActionID, request: ActionDecision, response: Response, session: Session = None,
) -> AssistantAnswer:
    with owned_farm(session, write=True) as records:
        answer = decide_action(records, action_id, request.decision)
    return spoken(answer, response)
