import base64
import re
from contextlib import contextmanager
from typing import Annotated

import httpx
from fastapi import APIRouter, Form, HTTPException, Path, Request, Response
from pydantic import TypeAdapter, ValidationError
from sarvamai.core.api_error import ApiError

from backend.database import connect
from backend.models.assistant import ActionDecision, AssistantAnswer, AssistantTurn, Intent, ReplyLanguage, RequestKey, Text
from backend.models.speech import MAX_SPEECH_CHARACTERS
from backend.routes.api import farm_advice
from backend.routes.farm import request_owner
from backend.routes.sarvam_errors import sarvam_rate_limit
from backend.routes.speech import speech_audio
from backend.routes.transcription import RawAudioCodec, RecordingUpload, transcribe_upload
from backend.services.farm_assistant import clarify, decide_action, prepare_answer, replay_proposal
from backend.services.agricultural_guidance import direct_guidance
from backend.services.farm_records import FarmRecords, MissingRecord, RecordConflict
from backend.services.sarvam_client import SarvamNotConfigured
from backend.services.sarvam_intent import InvalidIntentOutput, extract_intent

router = APIRouter(prefix="/farm/assistant")
Context = Annotated[str, Form(max_length=22000)]
ActionID = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
CONTEXT_ADAPTER = TypeAdapter(Annotated[list[Text], Form(max_length=3)])


@contextmanager
def owned_farm(request: Request, *, write: bool = False):
    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        owner = request_owner(request, db)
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


def spoken(answer: AssistantAnswer, response: Response, narrate: bool = True) -> AssistantAnswer:
    response.headers["Cache-Control"] = "no-store"
    if not narrate:
        return answer
    try:
        if len(answer.reply) > MAX_SPEECH_CHARACTERS:
            raise HTTPException(502, "Reply exceeds the speech limit.")
        audio = speech_audio(answer.reply, "en-IN") if answer.reply_language == "en-IN" else speech_audio(answer.reply)
        answer.audio_base64 = base64.b64encode(audio).decode("ascii")
    except HTTPException:
        # A failed audio call must never repeat or undo a committed write.
        answer.audio_unavailable = True
    return answer


def answer_turn(turn: AssistantTurn, request: Request) -> AssistantAnswer:
    direct = direct_guidance(turn.message, turn.reply_language)
    if direct:
        source_ids = {source.id for source in direct.sources}
        page = "/expenses" if "soil_health" in source_ids else "/profitability" if "farm_budget" in source_ids else None
        return AssistantAnswer(kind="advice", reply=direct.reply, sources=direct.sources, next_page=page)
    try:
        intent = extract_intent(turn)
    except InvalidIntentOutput:
        return clarify("Please repeat your request clearly." if turn.reply_language == "en-IN" else
                       "మీ అభ్యర్థన స్పష్టంగా అర్థం కాలేదు. మళ్లీ చెప్పండి.")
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
        with owned_farm(request) as records:
            profile = records.profile()
        advice = (farm_advice(turn.message, profile, turn.context, "en-IN") if turn.reply_language == "en-IN"
                  else farm_advice(turn.message, profile, turn.context))
        return AssistantAnswer(kind="advice", reply=advice.reply, sources=advice.sources)
    with owned_farm(request, write=intent.action in (
        Intent.add_expense, Intent.update_farm, Intent.add_income, Intent.add_reminder, Intent.add_inventory, Intent.record_sale, Intent.set_budget,
    )) as records:
        return prepare_answer(records, intent, turn)


@router.post("/turn")
def typed_turn(turn: AssistantTurn, response: Response, request: Request) -> AssistantAnswer:
    with owned_farm(request) as records:
        cached = replay_proposal(records, turn.request_id, "Review the proposal before confirming."
                                 if turn.reply_language == "en-IN" else "వివరాలు చూసి నిర్ధారించండి.")
    answer = cached or answer_turn(turn, request)
    answer.reply_language = turn.reply_language
    answer.transcript = turn.message
    return spoken(answer, response, turn.narrate)


@router.post("/voice")
def voice_turn(
    response: Response,
    request: Request,
    file: RecordingUpload,
    input_audio_codec: RawAudioCodec = None,
    context: Context = "[]",
    request_id: Annotated[RequestKey | None, Form()] = None,
    reply_language: Annotated[ReplyLanguage | None, Form()] = None,
    narrate: Annotated[bool, Form()] = True,
) -> AssistantAnswer:
    with owned_farm(request):
        pass
    try:
        earlier = CONTEXT_ADAPTER.validate_json(context)
    except ValidationError:
        raise HTTPException(422, "Invalid clarification context.") from None
    transcription = transcribe_upload(file, input_audio_codec, multilingual=True)
    text = transcription.transcript.strip()
    if not text:
        raise HTTPException(422, "No speech was transcribed. Try a clearer recording.")
    try:
        telugu = re.search(r"[\u0c00-\u0c7f]", text)
        detected = transcription.language_code or ""
        language = reply_language or ("te-IN" if telugu or detected.startswith("te") else "en-IN")
        turn = AssistantTurn(message=text, context=earlier, request_id=request_id, reply_language=language)
    except ValidationError:
        raise HTTPException(422, "The transcript was too long. Try a shorter request.") from None
    with owned_farm(request) as records:
        cached = replay_proposal(records, request_id, "Review the proposal before confirming."
                                 if language == "en-IN" else "వివరాలు చూసి నిర్ధారించండి.")
    answer = cached or answer_turn(turn, request)
    answer.transcript = text
    answer.language_code = transcription.language_code
    answer.language_probability = transcription.language_probability
    answer.reply_language = language
    return spoken(answer, response, narrate)


@router.post("/actions/{action_id}/decision")
def action_decision(
    action_id: ActionID, decision: ActionDecision, response: Response, request: Request,
) -> AssistantAnswer:
    with owned_farm(request, write=True) as records:
        answer = decide_action(records, action_id, decision.decision, decision.reply_language, decision.expenses)
    answer.reply_language = "te-IN" if re.match(r"(?:[0-9]+\s+)?[\u0c00-\u0c7f]", answer.reply) else decision.reply_language
    return spoken(answer, response)
