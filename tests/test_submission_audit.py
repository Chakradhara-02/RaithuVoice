import io
import os
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sarvamai.core.api_error import ApiError

from backend.main import app
from backend.models.transcription import TranscriptionResponse


def wav_clip(seconds):
    output = io.BytesIO()
    with wave.open(output, "wb") as recording:
        recording.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        recording.writeframes(bytes(32000 * seconds))
    return output.getvalue()


class SubmissionAuditTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_LOCAL_AI": "1", "RAITHUVOICE_DB_PATH": str(Path(folder) / "audit.sqlite3")}))
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)))
        self.client.post("/api/farm/session").raise_for_status()

    def test_oversized_body_stops_before_route_and_chunked_multipart_returns_413(self):
        with patch("backend.request_limits.AUDIO_BODY_LIMIT", 2048), patch(
            "backend.routes.transcription.transcribe_audio",
        ) as transcribe:
            path = "/api/transcribe"
            large = self.client.post(path, files={"file": ("large.wav", bytes(4096))})
            self.assertEqual(large.status_code, 413)

            def chunks():
                yield b'--limit\r\nContent-Disposition: form-data; name="file"; filename="test.wav"\r\n\r\n'
                yield bytes(4096)
                yield b"\r\n--limit--\r\n"

            streamed = self.client.post(path, content=chunks(), headers={"Content-Type": "multipart/form-data; boundary=limit"})
            self.assertIn("chunked", streamed.request.headers.get("transfer-encoding", ""))
            self.assertEqual(streamed.status_code, 413)
            transcribe.assert_not_called()

    def test_json_body_limit_and_cross_site_write(self):
        with patch("backend.request_limits.DEFAULT_BODY_LIMIT", 40):
            self.assertEqual(self.client.post("/api/chat", json={"message": "x" * 100}).status_code, 413)
        self.assertEqual(self.client.post("/api/farm/session", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        self.assertEqual(self.client.post("/api/farm/session", headers={"Sec-Fetch-Site": "same-origin"}).status_code, 204)

    def test_wav_duration_and_corrupt_upload_stop_before_sarvam(self):
        with patch("backend.services.sarvam_transcription.get_client") as get_client:
            sdk = get_client.return_value.speech_to_text.transcribe
            sdk.return_value = TranscriptionResponse(request_id="audit", transcript="పరీక్ష", language_code="te-IN")
            accepted = self.client.post("/api/transcribe", files={"file": ("at-limit.wav", wav_clip(30))})
            too_long = self.client.post("/api/transcribe", files={"file": ("over-limit.wav", wav_clip(31))})
            invalid = self.client.post("/api/transcribe", files={"file": ("corrupt.wav", b"not audio")})
            self.assertEqual((accepted.status_code, too_long.status_code, invalid.status_code), (200, 422, 422))
            self.assertEqual(sdk.call_count, 1)
            self.assertEqual(sdk.call_args.kwargs["model"], "saaras:v4")
            self.assertEqual(sdk.call_args.kwargs["language_code"], "te-IN")

    def test_rate_limit_hints_propagate_and_no_upstream_body_leaks(self):
        throttle = ApiError(status_code=429, headers={"Retry-After": "17"}, body="private upstream data")
        cases = [
            ("backend.routes.api.generate_reply", "/api/chat", {"json": {"message": "test"}}),
            ("backend.routes.speech.synthesize_wav", "/api/speak", {"json": {"text": "test"}}),
            ("backend.routes.transcription.transcribe_audio", "/api/transcribe",
             {"files": {"file": ("sample.wav", wav_clip(1))}}),
            ("backend.routes.assistant.extract_intent", "/api/farm/assistant/turn", {"json": {"message": "test"}}),
        ]
        self.client.post("/api/farm/session").raise_for_status()
        for target, path, options in cases:
            with self.subTest(path=path), patch(target, side_effect=throttle) as stub:
                response = self.client.post(path, **options)
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.headers.get("retry-after"), "17")
                self.assertNotIn("private upstream data", response.text)
                stub.assert_called_once()

    def test_audio_and_intent_network_errors_have_safe_statuses(self):
        cases = [
            ("backend.routes.speech.synthesize_wav", "/api/speak", {"json": {"text": "test"}}),
            ("backend.routes.transcription.transcribe_audio", "/api/transcribe",
             {"files": {"file": ("sample.wav", wav_clip(1))}}),
            ("backend.routes.assistant.extract_intent", "/api/farm/assistant/turn", {"json": {"message": "test"}}),
        ]
        for target, path, options in cases:
            for kind, status in ((httpx.ReadTimeout, 504), (httpx.ConnectError, 502)):
                with self.subTest(path=path, kind=kind), patch(target, side_effect=kind("private upstream data")) as stub:
                    response = self.client.post(path, **options)
                    self.assertEqual(response.status_code, status)
                    self.assertNotIn("private upstream data", response.text)
                    stub.assert_called_once()

    def test_invalid_retry_after_is_discarded(self):
        throttle = ApiError(status_code=429, headers={"retry-after": "corrupt retry hint"})
        with patch("backend.routes.speech.synthesize_wav", side_effect=throttle):
            response = self.client.post("/api/speak", json={"text": "test"})
        self.assertEqual(response.status_code, 429)
        self.assertNotIn("retry-after", response.headers)
