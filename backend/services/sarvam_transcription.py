from typing import BinaryIO

import av

from backend.models.transcription import TranscriptionResponse
from backend.services.sarvam_client import get_client

MAX_SECONDS = 30
MAX_BYTES = 32 * 1024 * 1024
PCM_CODEC = "pcm_s16le"
PCM_BYTES_PER_SECOND = 16_000 * 2

# FFmpeg demuxer names and representative extensions for the SDK upload.
AUDIO_FORMATS = {
    "wav": "wav",
    "mp3": "mp3",
    "aac": "aac",
    "aiff": "aiff",
    "ogg": "ogg",
    "flac": "flac",
    "mov": "mp4",  # Includes M4A
    "amr": "amr",
    "asf": "wma",
    "webm": "webm",
}
FORMAT_WHITELIST = ",".join([*AUDIO_FORMATS, "matroska"])


class InvalidAudio(ValueError):
    pass


class AudioTooLong(InvalidAudio):
    def __init__(self) -> None:
        super().__init__(f"Recordings must be {MAX_SECONDS} seconds or shorter.")


def reject_external_media(url, flags, options):
    raise PermissionError("External media references are disabled.")


def validate_audio(file: BinaryIO, size: int, raw_pcm: bool) -> str:
    if not size:
        raise InvalidAudio("The uploaded file is empty.")
    if raw_pcm:
        if size % 2:
            raise InvalidAudio("Raw PCM must contain complete 16-bit samples.")
        if size > MAX_SECONDS * PCM_BYTES_PER_SECOND:
            raise AudioTooLong
        return "pcm"

    try:
        with av.open(
            file,
            mode="r",
            options={"format_whitelist": FORMAT_WHITELIST, "err_detect": "explode"},
            io_open=reject_external_media,
        ) as container:
            extension = next(
                (AUDIO_FORMATS[name] for name in container.format.name.split(",")
                 if name in AUDIO_FORMATS),
                None,
            )
            if not extension or not container.streams.audio:
                raise InvalidAudio("Upload a supported recording with an audio track.")

            decoded_seconds = 0.0
            first_pts = None
            for frame in container.decode(audio=0):
                duration = frame.samples / frame.sample_rate
                decoded_seconds += duration
                # Include timestamp gaps as well as decoded samples.
                elapsed = decoded_seconds
                if frame.time is not None:
                    if first_pts is None:
                        first_pts = frame.time
                    elapsed = max(elapsed, frame.time - first_pts + duration)
                if elapsed > MAX_SECONDS + 1e-9:
                    raise AudioTooLong
            if not decoded_seconds:
                raise InvalidAudio("The recording contains no decodable audio.")
            return extension
    except (av.FFmpegError, OSError) as error:
        raise InvalidAudio("The recording is corrupt or uses an unsupported audio format.") from error
    finally:
        file.seek(0)


def transcribe_audio(
    file: BinaryIO, size: int, input_audio_codec: str | None, *, multilingual: bool = False
) -> TranscriptionResponse:
    extension = validate_audio(file, size, raw_pcm=input_audio_codec == PCM_CODEC)
    options = {"input_audio_codec": PCM_CODEC} if input_audio_codec == PCM_CODEC else {}
    result = get_client().speech_to_text.transcribe(
        file=(f"recording.{extension}", file, "application/octet-stream"),
        model="saaras:v4",
        language_code="unknown" if multilingual else "te-IN",
        mode="codemix" if multilingual else "transcribe",
        request_options={"max_retries": 0},
        **options,
    )
    return TranscriptionResponse(
        transcript=result.transcript,
        language_code=result.language_code,
        language_probability=result.language_probability,
        request_id=result.request_id,
    )
