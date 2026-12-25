from pydantic import BaseModel


class TranscriptionResponse(BaseModel):
    transcript: str
    language_code: str | None = None
    language_probability: float | None = None
    request_id: str | None = None
