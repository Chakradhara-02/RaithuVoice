import io
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from backend.main import app
from backend.models.crop_assessment import AssessmentInput, VisibleSigns
from backend.models.transcription import TranscriptionResponse
from backend.services.crop_assessment import make_assessment, prepare_image, reported_signs

ROUTE = "/api/v1/farm/crop-assessment"

FORM = {
    "crop": "groundnut", "stage": "flowering", "part": "leaves", "duration_days": 3,
    "distribution": "few", "soil_moisture": "moist", "description": "", "language": "en-IN", "consent": True,
}


def request_details(**changes):
    return AssessmentInput.model_validate({**FORM, **changes})


def photo_bytes():
    with Image.new("RGB", (1700, 900), "green") as photo, io.BytesIO() as buffer:
        exif = Image.Exif()
        exif[315] = "Private fixture metadata"
        exif[274] = 6
        photo.save(buffer, format="JPEG", exif=exif)
        return buffer.getvalue()


class CropAssessmentTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.db_path = Path(tmp) / "assessment.sqlite3"
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_LOCAL_AI": "1", "RAITHUVOICE_DB_PATH": str(self.db_path)}))
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)))

    def send(self, *, fields=None, photo=None, recording=None):
        import json
        files = {}
        if photo is not None:
            files["image"] = ("crop.jpg", photo, "image/jpeg")
        if recording is not None:
            files["audio"] = ("symptoms.m4a", recording, "audio/mp4")
        return self.client.post(ROUTE, data={"details": json.dumps({**FORM, **(fields or {})})}, files=files)

    def test_sanitize_rotates_resizes_and_strips_metadata(self):
        output = prepare_image(photo_bytes())
        with Image.open(io.BytesIO(output)) as photo:
            self.assertEqual(photo.format, "JPEG")
            self.assertEqual(photo.height, 1400)
            self.assertLess(photo.width, photo.height)
            self.assertFalse(photo.getexif())
            self.assertNotIn("icc_profile", photo.info)

    def test_auth_consent_and_image_validation_run_before_provider(self):
        content = photo_bytes()
        with patch("backend.routes.crop_assessment.read_visible_signs") as vision, patch(
            "backend.routes.crop_assessment.transcribe_upload",
        ) as speech:
            self.assertEqual(self.send(photo=content).status_code, 401)
            self.client.post("/api/farm/session").raise_for_status()
            self.assertEqual(self.send(photo=content, fields={"consent": False}, recording=b"voice").status_code, 422)
            self.assertEqual(self.send(photo=b"not a photo", recording=b"voice").status_code, 422)
            self.assertEqual(self.send().status_code, 422)
            self.assertEqual(self.send(photo=content, fields={"duration_days": -3}).status_code, 422)
            vision.assert_not_called()
            speech.assert_not_called()

    def test_photo_and_voice_are_grounded_and_no_farm_records_are_created(self):
        self.client.post("/api/farm/session").raise_for_status()
        observed = VisibleSigns(photo_quality="clear", plant_visible=True, signs=["leaf_spots"])
        with patch("backend.routes.crop_assessment.read_visible_signs", return_value=observed) as vision, patch(
            "backend.routes.crop_assessment.transcribe_upload",
            return_value=TranscriptionResponse(request_id="fixture", language_code="en-IN", transcript="There are brown spots."),
        ) as speech:
            response = self.send(photo=photo_bytes(), recording=b"fixture recording", fields={"distribution": "spreading"})
        data = response.raise_for_status().json()
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        self.assertEqual(data["observations"], [{"label": "Leaf spots", "evidence": "both"}])
        self.assertEqual(data["possible_causes"][0]["source_id"], "groundnut_symptoms")
        self.assertTrue(data["seek_local_help"])
        self.assertIn("ap_kvk", {row["id"] for row in data["sources"]})
        self.assertEqual(self.client.get("/api/v1/farm/expenses").json(), [])
        self.assertTrue(speech.call_args.kwargs["multilingual"])
        self.assertNotIn(b"Private fixture metadata", vision.call_args.args[0])

    def test_unsupported_or_unavailable_vision_returns_local_referral(self):
        self.client.post("/api/farm/session").raise_for_status()
        with patch("backend.routes.crop_assessment.read_visible_signs", side_effect=HTTPException(503, "unavailable")):
            data = self.send(photo=photo_bytes()).raise_for_status().json()
        self.assertTrue(data["image_unavailable"])
        self.assertEqual(data["possible_causes"], [])
        self.assertEqual(data["uncertainty"], "insufficient")
        self.assertTrue(data["seek_local_help"])

    def test_reported_signs_are_separate_and_negated_or_cross_crop_causes_do_not_match(self):
        self.assertEqual(reported_signs("No spots on leaves, plants are wilting."), {"wilting"})
        reported = make_assessment(request_details(crop="red_gram", part="whole_plant", description="Plants are wilting."), None, None)
        self.assertEqual(reported.observations[0].evidence, "reported")
        self.assertEqual(reported.possible_causes[0].source_id, "red_gram_wilt")
        self.assertEqual(reported.uncertainty, "limited")
        self.assertTrue(reported.seek_local_help)
        wrong_plant = make_assessment(
            request_details(crop="red_gram"),
            VisibleSigns(photo_quality="clear", plant_visible=False, signs=["webbed_leaves"]), None,
        )
        self.assertFalse(wrong_plant.observations)
        self.assertFalse(wrong_plant.possible_causes)
