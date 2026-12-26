import base64
import binascii

from backend.services.sarvam_client import get_client

MODEL = "bulbul:v4-flash"
SPEAKER = "kavitha_te_conversation"


class InvalidSpeechAudio(Exception):
    pass


def synthesize_wav(text: str, language: str = "te-IN") -> bytes:
    result = get_client().text_to_speech.convert(
        text=text,
        language_code=language,
        speaker="deven_en_conversation" if language == "en-IN" else SPEAKER,
        model=MODEL,
        output_audio_codec="wav",
        request_options={"max_retries": 0},
    )
    if not result.audios:
        raise InvalidSpeechAudio
    try:
        audio = base64.b64decode(result.audios[0], validate=True)
    except (binascii.Error, ValueError):
        raise InvalidSpeechAudio from None
    if len(audio) <= 44 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise InvalidSpeechAudio
    return audio
