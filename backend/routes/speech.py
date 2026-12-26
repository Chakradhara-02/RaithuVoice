import base64

import httpx
from fastapi import APIRouter, HTTPException, Response
from sarvamai.core.api_error import ApiError

from backend.models.speech import MAX_SPEECH_CHARACTERS, SpeakRequest, VoiceChatResponse
from backend.routes.api import chat_reply
from backend.routes.sarvam_errors import sarvam_rate_limit
from backend.routes.transcription import RawAudioCodec, RecordingUpload, transcribe_upload
from backend.services.sarvam_client import SarvamNotConfigured
from backend.services.sarvam_speech import InvalidSpeechAudio, synthesize_wav

router = APIRouter()


def speech_audio(text: str, language: str = "te-IN") -> bytes:
    try:
        return synthesize_wav(text, language) if language != "te-IN" else synthesize_wav(text)
    except SarvamNotConfigured:
        raise HTTPException(503, "Speech synthesis is unavailable. Set SARVAM_API_KEY on the server.") from None
    except httpx.TimeoutException:
        raise HTTPException(504, "Sarvam speech synthesis timed out. Please retry.") from None
    except httpx.RequestError:
        raise HTTPException(502, "Could not reach Sarvam for speech synthesis.") from None
    except InvalidSpeechAudio:
        raise HTTPException(502, "Sarvam did not return usable WAV audio.") from None
    except ApiError as error:
        if error.status_code == 429:
            raise sarvam_rate_limit(error) from None
        if error.status_code == 402:
            raise HTTPException(503, "The server's Sarvam account is out of credits.") from None
        if error.status_code in (401, 403):
            raise HTTPException(503, "Sarvam rejected the server's credentials.") from None
        raise HTTPException(502, "Sarvam could not synthesize speech.") from None


@router.post(
    "/speak",
    response_class=Response,
    responses={200: {"content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}}}},
)
def speak(request: SpeakRequest) -> Response:
    return Response(speech_audio(request.text), media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/voice-chat")
def voice_chat(
    response: Response,
    file: RecordingUpload,
    input_audio_codec: RawAudioCodec = None,
) -> VoiceChatResponse:
    transcription = transcribe_upload(file, input_audio_codec)
    transcript = transcription.transcript.strip()
    if not transcript:
        raise HTTPException(422, "No speech was transcribed. Try a clearer recording.")

    reply = chat_reply(transcript)
    if len(reply) > MAX_SPEECH_CHARACTERS:
        raise HTTPException(502, "The chat reply was too long for speech synthesis. Try a shorter question.")
    audio = speech_audio(reply)
    response.headers["Cache-Control"] = "no-store"
    return VoiceChatResponse(
        transcript=transcript,
        language_code=transcription.language_code,
        reply=reply,
        audio_base64=base64.b64encode(audio).decode("ascii"),
    )
