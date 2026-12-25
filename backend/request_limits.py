from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.services.sarvam_transcription import MAX_BYTES

DEFAULT_BODY_LIMIT = 128 * 1024
AUDIO_BODY_LIMIT = MAX_BYTES + 256 * 1024
AUDIO_PATHS = {"/api/transcribe", "/api/voice-chat", "/api/farm/assistant/voice"}


class RequestLimits:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            await self.app(scope, receive, send)
            return

        path = scope["path"].rstrip("/")
        headers = Headers(scope=scope)
        if path.startswith("/api/farm/") and headers.get("sec-fetch-site") == "cross-site":
            await JSONResponse({"detail": "Cross-site farm changes are not allowed."}, 403)(scope, receive, send)
            return
        limit = AUDIO_BODY_LIMIT if path in AUDIO_PATHS else DEFAULT_BODY_LIMIT
        too_large = JSONResponse({"detail": "The request exceeds the upload size limit."}, 413)
        content_length_text = headers.get("content-length", "0")
        if not content_length_text.isascii() or not content_length_text.isdecimal():
            await JSONResponse({"detail": "Invalid Content-Length."}, 400)(scope, receive, send)
            return
        if len(content_length_text) > 15:
            await too_large(scope, receive, send)
            return
        content_length = int(content_length_text)
        if content_length > limit:
            await too_large(scope, receive, send)
            return

        received = 0
        exceeded = False

        async def limited_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    if headers.get("content-type", "").lower().startswith("multipart/form-data"):
                        # Let Starlette close any temporary files opened by the parser.
                        raise MultiPartException("Request body is too large.")
                    raise HTTPException(413, "The request exceeds the upload size limit.")
            return message

        async def limited_send(message: Message) -> None:
            if exceeded:
                if message["type"] == "http.response.start":
                    await too_large(scope, receive, send)
                return
            await send(message)

        await self.app(scope, limited_receive, limited_send)
