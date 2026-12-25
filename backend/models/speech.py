from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

MAX_SPEECH_CHARACTERS = 2500


class SpeakRequest(BaseModel):
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_SPEECH_CHARACTERS
        ),
    ]


class VoiceChatResponse(BaseModel):
    transcript: str
    language_code: str | None
    reply: str
    audio_base64: str
    audio_content_type: Literal["audio/wav"] = "audio/wav"
