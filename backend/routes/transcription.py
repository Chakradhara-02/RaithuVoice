from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from sarvamai.core.api_error import ApiError

from backend.models.transcription import TranscriptionResponse
from backend.routes.sarvam_errors import sarvam_rate_limit
from backend.services.sarvam_client import SarvamNotConfigured
from backend.services.sarvam_transcription import MAX_BYTES, InvalidAudio, transcribe_audio

router = APIRouter()
RecordingUpload = Annotated[UploadFile, File(description="Audio recording up to 30 seconds")]
RawAudioCodec = Annotated[Literal["pcm_s16le"] | None, Form()]


@router.post("/transcribe")
def transcribe(
    file: RecordingUpload,
    input_audio_codec: RawAudioCodec = None,
) -> TranscriptionResponse:
    return transcribe_upload(file, input_audio_codec)


def transcribe_upload(file: UploadFile, input_audio_codec: str | None, *, multilingual: bool = False) -> TranscriptionResponse:
    size = file.size or 0
    if size > MAX_BYTES:
        raise HTTPException(413, "The recording exceeds the 32 MiB upload limit.")

    try:
        if multilingual:
            return transcribe_audio(file.file, size, input_audio_codec, multilingual=True)
        return transcribe_audio(file.file, size, input_audio_codec)
    except InvalidAudio as error:
        raise HTTPException(422, str(error)) from None
    except SarvamNotConfigured:
        raise HTTPException(503, "Transcription is unavailable. Set SARVAM_API_KEY on the server.") from None
    except httpx.TimeoutException:
        raise HTTPException(504, "Sarvam did not respond in time. Please retry.") from None
    except httpx.RequestError:
        raise HTTPException(502, "Could not reach Sarvam for transcription.") from None
    except ApiError as error:
        if error.status_code in (400, 415, 422):
            raise HTTPException(422, "Sarvam could not read the recording. Check its format and duration.") from None
        if error.status_code == 429:
            raise sarvam_rate_limit(error) from None
        if error.status_code == 402:
            raise HTTPException(503, "The server's Sarvam account is out of credits.") from None
        if error.status_code in (401, 403):
            raise HTTPException(503, "Sarvam rejected the server's credentials.") from None
        raise HTTPException(502, "Sarvam could not complete the transcription.") from None
