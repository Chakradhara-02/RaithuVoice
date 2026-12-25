import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.main import app
from backend.models.agriculture import AgriculturalAdvice
from backend.models.assistant import AssistantTurn, ExtractedIntent
from backend.models.transcription import TranscriptionResponse
from backend.services.sarvam_intent import InvalidIntentOutput, TOOL_NAME, extract_intent

FARM = "/api/farm"
ASSISTANT = FARM + "/assistant"
COMMAND = "వేరుశనగ విత్తనాలకు 500 రూపాయలు ఖర్చు నమోదు చేయండి."
PROFILE = {
    "name": "Test farmer", "district": "Test district", "area_acres": "2",
    "soil_type": "Test soil", "irrigation_type": "Test irrigation", "crops": ["Groundnut"],
}


def extraction(**changes):
    return ExtractedIntent.model_validate({
        "action": "add_expense", "crop": "వేరుశనగ", "category": "seeds",
        "amount_rupees": "500", "amount_evidence": "500 రూపాయలు",
        "description": "వేరుశనగ విత్తనాలు", **changes,
    })


class AssistantActionTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_DB_PATH": str(Path(temp) / "test.sqlite3")}))
        self.client = self.enterContext(TestClient(app))
        self.extract = self.enterContext(patch("backend.routes.assistant.extract_intent", return_value=extraction()))
        self.audio = self.enterContext(patch("backend.routes.assistant.speech_audio", return_value=b"mock audio"))
        self.client.post(FARM + "/session").raise_for_status()
        self.client.put(FARM + "/profile", json=PROFILE).raise_for_status()
        self.season = self.client.post(FARM + "/seasons", json={"name": "Test season", "crop": "Groundnut"}).json()

    def turn(self, message=COMMAND, context=None):
        result = self.client.post(ASSISTANT + "/turn", json={"message": message, "context": context or []})
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def decide(self, proposal, decision="confirm"):
        return self.client.post(f"{ASSISTANT}/actions/{proposal['id']}/decision", json={"decision": decision})

    def expenses(self):
        return self.client.get(FARM + "/expenses").json()

    def test_telugu_voice_requires_explicit_confirmation_and_duplicate_is_idempotent(self):
        with patch("backend.routes.assistant.transcribe_upload", return_value=TranscriptionResponse(
            request_id="test", transcript=COMMAND, language_code="te-IN",
        )):
            result = self.client.post(ASSISTANT + "/voice", files={"file": ("fixture.wav", b"fixture")})
        self.assertEqual(result.status_code, 200, result.text)
        answer = result.json()
        self.assertEqual(answer["transcript"], COMMAND)
        self.assertEqual(answer["kind"], "proposal")
        self.assertEqual(answer["action"]["proposal"]["expense"]["amount_rupees"], "500")
        self.assertEqual(self.expenses(), [])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.decide(answer["action"]), range(2)))
        self.assertEqual([item.status_code for item in results], [200, 200])
        self.assertEqual(results[0].json(), results[1].json())
        self.assertIn("నమోదు చేశాను", results[0].json()["reply"])
        self.assertTrue(results[0].json()["audio_base64"])
        records = self.expenses()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["amount_paise"], 50000)
        self.assertEqual(records[0]["season_id"], self.season["id"])

    def test_missing_field_and_telugu_followup(self):
        self.extract.return_value = extraction(amount_rupees=None, amount_evidence=None)
        first = self.turn("వేరుశనగ విత్తనాల ఖర్చు నమోదు చేయండి.")
        self.assertEqual(first["kind"], "clarify")
        self.assertIn("ఎంత", first["reply"])
        self.assertIsNone(first["action"])
        self.extract.return_value = extraction(amount_evidence="ఐదు వందల రూపాయలు")
        followup = self.turn("ఐదు వందల రూపాయలు.", [first["transcript"]])
        self.assertEqual(followup["kind"], "proposal")
        self.assertEqual(self.expenses(), [])

    def test_ambiguous_approximate_and_partial_amounts_are_rejected(self):
        for command, evidence in [
            ("వేరుశనగ విత్తనాలకు 500 లేదా 600 రూపాయలు.", "500"),
            ("వేరుశనగ విత్తనాలకు సుమారు 500 రూపాయలు.", "500 రూపాయలు"),
            ("వేరుశనగ విత్తనాలకు 500.50 రూపాయలు.", "500"),
        ]:
            with self.subTest(command=command):
                self.extract.return_value = extraction(amount_evidence=evidence, ambiguous_amount=False)
                answer = self.turn(command)
                self.assertEqual(answer["kind"], "clarify")
                self.assertIsNone(answer["action"])
        self.assertEqual(self.expenses(), [])

    def test_explicit_telugu_crop_category_and_currency_fill_omitted_tool_fields(self):
        self.extract.return_value = ExtractedIntent(action="add_expense")
        proposal = self.turn("వేరుశనగ విత్తనాలకు ₹500 ఖర్చు నమోదు చేయండి.")
        self.assertEqual(proposal["kind"], "proposal")
        self.assertEqual(proposal["action"]["proposal"]["crop"], "Groundnut")
        self.assertEqual(proposal["action"]["proposal"]["expense"]["amount_rupees"], "500")
        self.assertEqual(proposal["action"]["proposal"]["expense"]["category"], "seeds")
        self.assertEqual(self.expenses(), [])
        self.assertEqual(self.turn("వేరుశనగ విత్తనాలకు ₹500 లేదా ₹600 ఖర్చు నమోదు చేయండి.")["kind"], "clarify")

    def test_cancel_and_ownership(self):
        proposal = self.turn()["action"]
        with TestClient(app) as other:
            other.post(FARM + "/session")
            url = f"{ASSISTANT}/actions/{proposal['id']}/decision"
            self.assertEqual(other.post(url, json={"decision": "confirm"}).status_code, 404)
        self.assertEqual(self.decide(proposal, "cancel").json()["kind"], "cancelled")
        self.assertEqual(self.decide(proposal, "cancel").json()["kind"], "cancelled")
        self.assertEqual(self.decide(proposal).status_code, 409)
        self.assertEqual(self.expenses(), [])

    def test_spoken_agreement_and_changed_season_do_not_save(self):
        proposal = self.turn()["action"]
        self.extract.return_value = ExtractedIntent(action="general")
        with patch("backend.routes.assistant.farm_advice", return_value=AgriculturalAdvice(reply="నిర్ధారణ బటన్ ఉపయోగించండి.")):
            self.assertEqual(self.turn("అవును, సేవ్ చేయండి.")["kind"], "advice")
        url = f"{ASSISTANT}/actions/{proposal['id']}/decision"
        self.assertEqual(self.client.post(url, json={"decision": "yes"}).status_code, 422)
        self.client.put(f"{FARM}/seasons/{self.season['id']}", json={
            "name": "Changed test season", "crop": "Groundnut",
        }).raise_for_status()
        self.assertEqual(self.decide(proposal).status_code, 409)
        self.assertEqual(self.expenses(), [])

    def test_profile_changes_and_read_only_expense_intents(self):
        self.extract.return_value = ExtractedIntent(action="update_farm", farm_changes={"district": "Updated test district"})
        pending = self.turn("నా జిల్లా వివరాలు మార్చండి.")["action"]
        self.assertEqual(self.client.get(FARM + "/profile").json()["district"], "Test district")
        self.assertEqual(self.decide(pending).json()["kind"], "confirmed")
        self.assertEqual(self.client.get(FARM + "/profile").json()["district"], "Updated test district")
        self.extract.return_value = extraction()
        self.decide(self.turn()["action"]).raise_for_status()
        for action in ("total_expenses", "crop_expenses"):
            self.extract.return_value = ExtractedIntent(action=action, crop="వేరుశనగ")
            result = self.turn("ఖర్చులు ఎంత?")
            self.assertIn("500", result["reply"])
            self.assertIsNone(result["action"])

    def test_audio_failure_preserves_committed_record(self):
        proposal = self.turn()["action"]
        self.audio.side_effect = HTTPException(502)
        result = self.decide(proposal)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["kind"], "confirmed")
        self.assertTrue(result.json()["audio_unavailable"])
        self.audio.side_effect = None
        self.assertTrue(self.decide(proposal).json()["audio_base64"])
        self.assertEqual(len(self.expenses()), 1)

    def test_comparison_requires_grounded_assumptions_and_uses_decimal_backend(self):
        self.extract.return_value = ExtractedIntent(action="compare_profitability", comparison={
            "unit": "quintal", "area_acres": "2", "crops": [{
                "crop": "groundnut", "yield_per_acre": "5", "price_per_unit_rupees": "1000",
                "cost_per_acre_rupees": "2000", "additional_expenses_rupees": "500",
            }],
        })
        self.assertEqual(self.turn("వేరుశనగ లాభం ఎంత?")["kind"], "clarify")
        answer = self.turn("2 ఎకరాలు వేరుశనగ, ఎకరాకు 5 క్వింటాళ్లు, ధర 1000, ఎకరా ఖర్చు 2000, అదనపు ఖర్చు 500.")
        self.assertEqual(answer["kind"], "comparison")
        self.assertEqual(answer["comparison"]["highest_profit_rupees"], "5500.00")
        self.assertEqual(self.expenses(), [])


class SarvamExtractionTests(unittest.TestCase):
    def test_tool_arguments_are_parsed_and_unknown_tools_rejected(self):
        with patch("backend.services.sarvam_intent.get_client") as get_client:
            call = SimpleNamespace(function=SimpleNamespace(name=TOOL_NAME, arguments=extraction().model_dump_json()))
            completions = get_client.return_value.chat.completions
            completions.return_value = SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(tool_calls=[call])
            )])
            self.assertEqual(extract_intent(AssistantTurn(message=COMMAND)).amount_rupees, "500")
            self.assertEqual(completions.call_args.kwargs["tool_choice"]["function"]["name"], TOOL_NAME)
            call.function.name = "unrecognized_tool"
            with self.assertRaises(InvalidIntentOutput):
                extract_intent(AssistantTurn(message=COMMAND))
            call.function.name = TOOL_NAME
            call.function.arguments = '{"action":"add_expense","sql":"unrecognized field"}'
            with self.assertRaises(InvalidIntentOutput):
                extract_intent(AssistantTurn(message=COMMAND))
