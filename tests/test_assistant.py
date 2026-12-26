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
from backend.services.farm_records import FarmRecords, RecordConflict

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
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_LOCAL_AI": "1", "RAITHUVOICE_DB_PATH": str(Path(temp) / "test.sqlite3")}))
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)))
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

    def test_batch_followup_and_duplicate_submission(self):
        command = "విత్తనాలకు 2500, ఎరువులకు 3500, కూలీలకు 1500 రూపాయలు ఖర్చు చేశాను."
        self.extract.return_value = ExtractedIntent(action="add_expense")
        self.assertEqual(self.turn(command)["kind"], "clarify")
        self.extract.return_value = ExtractedIntent(action="add_expense", expenses=[{"category": "seeds"}])
        payload = {"message": "వేరుశనగ, Test season", "context": [command],
                   "request_id": "a" * 32}
        first = self.client.post(ASSISTANT + "/turn", json=payload).json()
        again = self.client.post(ASSISTANT + "/turn", json=payload).json()
        self.assertEqual(first["action"], again["action"])
        batch = first["action"]["proposal"]
        self.assertEqual(batch["total_paise"], 750000)
        self.assertEqual([item["expense"]["category"] for item in batch["items"]], ["seeds", "fertilizer", "labour"])
        self.assertEqual(self.expenses(), [])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.decide(first["action"]), range(2)))
        self.assertEqual([r.status_code for r in results], [200, 200])
        self.assertEqual(len(self.expenses()), 3)
        self.assertEqual(sum(row["amount_paise"] for row in self.expenses()), 750000)
        self.assertEqual(self.client.post(ASSISTANT + "/turn", json=payload).json()["kind"], "confirmed")

    def test_batch_rejects_ambiguous_and_uncategorized_amounts(self):
        self.extract.return_value = ExtractedIntent(action="add_expense")
        for text in (
            "Groundnut seeds 2500 or 3000, labour 1500",
            "Groundnut seeds 2500, fertilizer, labour 1500",
            "Groundnut seeds -2500, labour 1500",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.turn(text)["kind"], "clarify")
        self.assertEqual(self.expenses(), [])

    def test_batch_confirmation_rolls_back_if_any_write_fails(self):
        self.extract.return_value = ExtractedIntent(action="add_expense")
        proposal = self.turn("Groundnut seeds 2500, labour 1500")["action"]
        save = FarmRecords.save_expense

        def fail_second(records, expense):
            if expense.category == "labour":
                raise RecordConflict("Controlled second-write failure.")
            return save(records, expense)

        with patch.object(FarmRecords, "save_expense", fail_second):
            self.assertEqual(self.decide(proposal).status_code, 409)
        self.assertEqual(self.expenses(), [])
        self.assertEqual(self.decide(proposal).status_code, 200)
        self.assertEqual(len(self.expenses()), 2)

    def test_mixed_speech_and_english_voice_use_expected_language(self):
        self.extract.return_value = ExtractedIntent(action="add_expense")
        for text, source_lang, reply_lang in (
            ("వేరుశనగ seeds ₹2,500, fertilizer 3500 and labour 1500", "en-IN", "te-IN"),
            ("Groundnut seeds 2500, fertilizer 3500 and labour 1500 rupees", "en-IN", "en-IN"),
            ("Groundnut seeds cost two thousand five hundred rupees, fertilizer cost three thousand five hundred rupees, and labor cost one thousand five hundred rupees.", "en-IN", "en-IN"),
        ):
            with self.subTest(text=text), patch(
                "backend.routes.assistant.transcribe_upload",
                return_value=TranscriptionResponse(request_id="test", transcript=text, language_code=source_lang),
            ) as stt:
                response = self.client.post(ASSISTANT + "/voice", files={"file": ("fixture.wav", b"fixture")})
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["kind"], "proposal", result["reply"])
                self.assertEqual(result["reply_language"], reply_lang)
                self.assertEqual(result["action"]["proposal"]["total_paise"], 750000)
                self.assertTrue(stt.call_args.kwargs["multilingual"])
                if reply_lang == "en-IN":
                    self.audio.assert_called_with(result["reply"], "en-IN")

    def test_edit_batch_validates_all_items_and_replays_original_confirmation(self):
        self.extract.return_value = ExtractedIntent(action="add_expense")
        action = self.turn("Groundnut seeds 2500, fertilizer 3500, labour 1500")["action"]
        edits = [row["expense"] for row in action["proposal"]["items"]]
        edits[0].update(amount_rupees="2100.75", spent_on="2026-05-12",
                        description_te="వేరుశనగ విత్తనాలు", description_en="Groundnut seed")
        path = f"{ASSISTANT}/actions/{action['id']}/decision"
        valid = {"decision": "confirm", "reply_language": "en-IN", "expenses": edits}
        missing = {**valid, "expenses": [{**edits[0], "season_id": 99999}, *edits[1:]]}
        bad_amount = {**valid, "expenses": [*edits[:2], {**edits[2], "amount_rupees": "-12"}]}
        self.assertEqual(self.client.post(path, json=missing).status_code, 404)
        self.assertEqual(self.client.post(path, json=bad_amount).status_code, 422)
        self.assertEqual(self.client.post(path, json={**valid, "expenses": edits[:2]}).status_code, 409)
        self.assertEqual(self.expenses(), [])
        receipt = self.client.post(path, json=valid).json()
        self.assertEqual(receipt["reply"], "Saved 3 expenses totaling 7100.75 rupees.")
        changed = {**valid, "expenses": [{**edits[0], "amount_rupees": "1"}, *edits[1:]]}
        self.assertEqual(self.client.post(path, json=changed).json()["reply"], receipt["reply"])
        rows = self.expenses()
        self.assertEqual(sum(row["amount_paise"] for row in rows), 710075)
        seed = next(row for row in rows if row["category"] == "seeds")
        self.assertEqual((seed["description_te"], seed["description_en"], seed["spent_on"]),
                         ("వేరుశనగ విత్తనాలు", "Groundnut seed", "2026-05-12"))

    def test_each_clause_keeps_its_own_crop_and_date(self):
        millet = self.client.post(FARM + "/seasons", json={"name": "Monsoon 2026", "crop": "Millets"}).json()
        self.extract.return_value = ExtractedIntent(action="add_expense", expenses=[
            {"category": "seeds", "crop": "Groundnut", "transaction_date": "2026-06-10",
             "description_en": "Seed bags", "description_te": "విత్తనాల సంచులు"},
            {"category": "diesel", "crop": "Millets", "transaction_date": "2026-06-11"},
        ])
        result = self.turn("Groundnut seeds 2500 on 2026-06-10; Monsoon 2026 Millets డీజిల్ 350 on 2026-06-11")
        self.assertEqual(result["kind"], "proposal", result["reply"])
        first, second = [item["expense"] for item in result["action"]["proposal"]["items"]]
        self.assertEqual((first["season_id"], first["spent_on"], first["description_en"]),
                         (self.season["id"], "2026-06-10", "Seed bags"))
        self.assertEqual((second["season_id"], second["spent_on"], second["amount_rupees"]),
                         (millet["id"], "2026-06-11", "350"))
        self.assertEqual(self.decide(result["action"], "cancel").status_code, 200)
        self.assertEqual(self.decide(result["action"]).status_code, 409)
        self.assertEqual(self.expenses(), [])

    def test_multiple_categories_without_punctuation_and_mismatched_amount(self):
        command = "Groundnut seeds 2500 fertilizer 3500 labour 1500"
        self.extract.return_value = ExtractedIntent(action="add_expense", expenses=[
            {"category": "seeds", "amount_rupees": "3500"},
            {"category": "fertilizer", "amount_rupees": "2500"},
            {"category": "labour", "amount_rupees": "1500"},
        ])
        self.assertEqual(self.turn(command)["kind"], "clarify")
        self.extract.return_value = ExtractedIntent(action="add_expense")
        result = self.turn(command)
        self.assertEqual(result["kind"], "proposal", result["reply"])
        self.assertEqual(result["action"]["proposal"]["total_paise"], 750000)

    def test_unspecified_date_uses_local_date_even_if_tool_guesses_a_date(self):
        self.extract.return_value = ExtractedIntent(action="add_expense", expenses=[
            {"category": "seeds", "transaction_date": "2035-01-02"},
            {"category": "labour", "transaction_date": "2035-01-03"},
        ])
        proposal = self.turn("Groundnut seeds 2500, labour 1500")["action"]["proposal"]
        dates = {item["expense"]["spent_on"] for item in proposal["items"]}
        self.assertEqual(len(dates), 1)
        self.assertTrue(dates.isdisjoint({"2035-01-02", "2035-01-03"}))

    def test_management_intents_are_read_only_until_confirmation(self):
        cases = [
            ("Groundnut income ₹3500 received yesterday", {"action": "add_income",
                "amount_rupees": "3500", "amount_evidence": "₹3500", "income_category": "Crop sale"}, "income"),
            ("Remind me to call the buyer tomorrow", {"action": "add_reminder", "reminder_title": "Call buyer"}, "reminders"),
            ("Add 2.125 kg of seed to inventory", {"action": "add_inventory", "inventory_name": "Seed",
                "inventory_unit": "kg", "inventory_quantity": "2.125"}, "inventory"),
        ]
        for message, intent, resource in cases:
            with self.subTest(resource=resource):
                self.extract.return_value = ExtractedIntent.model_validate(intent)
                result = self.turn(message)
                self.assertEqual(result["kind"], "proposal", result["reply"])
                path = f"/api/v1/farm/{resource}"
                self.assertEqual(self.client.get(path).json(), [])
                self.decide(result["action"]).raise_for_status()
                self.decide(result["action"]).raise_for_status()
                self.assertEqual(len(self.client.get(path).json()), 1)
        self.extract.return_value = ExtractedIntent(action="financial_summary")
        result = self.turn("What is my net cash?")
        self.assertIn("3500", result["reply"])
        self.assertEqual(result["next_page"], "/reports")

    def test_proposal_network_retry_skips_a_second_model_classification(self):
        payload = {"message": COMMAND, "request_id": "b" * 32}
        first = self.client.post(ASSISTANT + "/turn", json=payload).json()
        with patch("backend.routes.assistant.extract_intent", side_effect=AssertionError("Unexpected second call")):
            second = self.client.post(ASSISTANT + "/turn", json=payload).json()
        self.assertEqual(first["action"], second["action"])
        self.assertEqual(self.expenses(), [])

    def test_cancel_and_ownership(self):
        proposal = self.turn()["action"]
        with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as other:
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
            completions = get_client.return_value.chat.completions_v2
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
