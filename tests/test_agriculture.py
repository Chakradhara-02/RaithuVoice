import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.models.agriculture import AgriculturalAdvice
from backend.models.assistant import ExtractedIntent
from backend.services.agriculture_sources import SOURCES
from backend.services.agricultural_guidance import checked_answer, prompt_messages, source_set
from backend.services.sarvam_chat import ADVICE_TOOL, generate_advice
from scripts.evaluate_agriculture import ANANTAPUR, CASES, KURNOOL, NANDYAL


def ids(evidence):
    return {item.reference.id for item in evidence}


class AgricultureGuidanceTests(unittest.TestCase):
    def test_local_groundnut_and_explicit_crop_over_saved_crop(self):
        chosen = ids(source_set("పొలం పొడిగా ఉంది. నీళ్లు ఎలా పెట్టాలి?", [], ANANTAPUR))
        self.assertTrue({"groundnut_water", "groundnut_furrows", "anantapur_dryland"} <= chosen)
        red_gram = ids(source_set("కంది పూతకు నీరు ఎలా పెట్టాలి?", [], ANANTAPUR))
        self.assertIn("red_gram_water", red_gram)
        self.assertNotIn("groundnut_water", red_gram)
        self.assertNotIn("anantapur_dryland", ids(source_set("కంది పూతకు నీరు ఎలా పెట్టాలి?", [], KURNOOL)))

    def test_millet_specific_and_generic_evidence(self):
        pearl = ids(source_set("సజ్జ పూతలో వర్షం లేకపోతే?", [], NANDYAL))
        self.assertIn("pearl_millet", pearl)
        generic = ids(source_set("చిరుధాన్యాలకు నీరు ఎప్పుడు అవసరం?", [], NANDYAL))
        self.assertIn("small_millets", generic)
        self.assertNotIn("pearl_millet", generic)
        foxtail = ids(source_set("కొర్ర పంటలో నేల తడి ఎలా ఉంచాలి?", [], NANDYAL))
        self.assertIn("foxtail_millet", foxtail)

    def test_topic_retrieval_prefers_crop_specific_sources_and_scopes_history(self):
        harvest = ids(source_set("Groundnut pods: how do I harvest and store them?", ["Red gram plants are wilting"], KURNOOL))
        self.assertIn("groundnut_storage", harvest)
        self.assertNotIn("red_gram_wilt", harvest)
        self.assertNotIn("groundnut_water", harvest)
        self.assertIn("groundnut_storage", ids(source_set("When should I dig and dry my groundnut pods?", [], ANANTAPUR)))
        seeds = ids(source_set("I need seed for red gram", [], ANANTAPUR))
        self.assertIn("red_gram_seeds", seeds)
        millet = ids(source_set("Finger millet leaves have grey spots and possible blast", [], NANDYAL))
        self.assertIn("finger_millet_blast", millet)
        self.assertNotIn("pearl_millet_mildew", millet)
        unsupported = ids(source_set("Which seed variety is best for tomato?", ["I grow groundnut"], ANANTAPUR))
        self.assertEqual(unsupported, {"ap_kvk"})

    def test_model_citations_must_belong_to_retrieved_evidence(self):
        def response(source_ids):
            function = SimpleNamespace(name=ADVICE_TOOL, arguments=json.dumps({
                "reply": "Dry the pods before storing them.", "source_ids": source_ids,
            }))
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[SimpleNamespace(function=function)]))])
        with patch("backend.services.sarvam_chat.get_client") as sdk:
            completions = sdk.return_value.chat.completions_v2
            completions.side_effect = [response(["groundnut_storage"]), response(["unknown_source"])]
            valid = generate_advice("How should I store groundnut?", ANANTAPUR, language="en-IN")
            invalid = generate_advice("How should I store groundnut?", ANANTAPUR, language="en-IN")
        self.assertEqual([ref.id for ref in valid.sources], ["groundnut_storage"])
        self.assertEqual(invalid.sources, [])
        self.assertIn("verified information", invalid.reply)

    def test_bilingual_referral_skips_model_for_chemical_or_serious_questions(self):
        with patch("backend.services.sarvam_chat.get_client") as sdk:
            chemical = generate_advice("Which pesticide should I spray for red gram?", language="en-IN")
            severe = generate_advice("కంది మొక్కలు వేగంగా వాడిపోతున్నాయి.", language="te-IN")
        sdk.assert_not_called()
        self.assertIn("local KVK", chemical.reply)
        self.assertIn("త్వరగా", severe.reply)
        self.assertTrue(all([source.id for source in answer.sources] == ["ap_kvk"] for answer in (chemical, severe)))

    def test_profile_prompt_carries_stage_only_in_farmer_text_and_excludes_name(self):
        history = ["కంది పూత దశలో ఉంది."]
        question = "భూమి లోపల తడిగా ఉంది. ఇప్పుడు నీళ్లు ఇవ్వాలా?"
        evidence = source_set(question, history, KURNOOL)
        system, user = prompt_messages(question, history, {**KURNOOL, "name": "private"}, evidence)
        self.assertIn("OFFICIAL SOURCE NOTES", system)
        payload = json.loads(user)
        self.assertEqual(payload["saved_farm"], KURNOOL)
        self.assertEqual(payload["earlier_farmer_messages"], history)
        self.assertNotIn("private", user)
        self.assertNotIn("stage", payload["saved_farm"])

    def test_live_lookup_requests_return_official_links_without_model(self):
        with patch("backend.services.sarvam_chat.get_client") as sdk:
            price = generate_advice("ఈ రోజు వేరుశనగ మార్కెట్ ధర ఎంత?", ANANTAPUR)
            rain = generate_advice("రేపు నంద్యాలలో వర్షం పడుతుందా?", NANDYAL)
        sdk.assert_not_called()
        self.assertEqual([source.id for source in price.sources], ["enam_prices"])
        self.assertEqual([source.id for source in rain.sources], ["imd_agromet"])
        self.assertIn("అందుబాటులో లేవు", price.reply)
        self.assertIn("అందుబాటులో లేదు", rain.reply)

    def test_output_guard_replaces_chemical_recipe_and_marks_symptom_uncertainty(self):
        evidence = [SOURCES["red_gram_wilt"]]
        question = "కంది మొక్కలు వాడిపోతున్నాయి."
        rejected = checked_answer("పిచికారీ చేయడానికి 2 ml per litre కలపండి.", question, [], evidence)
        self.assertNotIn("2 ml", rejected.reply)
        self.assertIn("ap_kvk", {ref.id for ref in rejected.sources})
        scoped = checked_answer("వేర్ల దగ్గర గోధుమ రంగు ఉందేమో చూడండి.", question, [], evidence)
        self.assertIn("నిర్ధారించలేం", scoped.reply)

    def test_break_even_uses_saleable_yield_without_model_arithmetic(self):
        with patch("backend.services.sarvam_chat.get_client") as sdk:
            answer = generate_advice("గిట్టుబాటు ధర ఎలా లెక్కించాలి?", ANANTAPUR)
        sdk.assert_not_called()
        self.assertIn("దిగుబడితో భాగించండి", answer.reply)
        self.assertEqual(answer.sources[0].id, "farm_budget")

    def test_expense_management_separates_budget_and_actuals(self):
        with patch("backend.services.sarvam_chat.get_client") as sdk:
            answer = generate_advice("ఎరువులు, కూలీల ఖర్చులను ఎలా నియంత్రించాలి?", KURNOOL)
        sdk.assert_not_called()
        self.assertIn("అంచనా ఖర్చుతో అసలు ఖర్చును పోల్చి", answer.reply)
        self.assertEqual({ref.id for ref in answer.sources}, {"farm_budget", "soil_health"})

    def test_output_guard_respects_standing_crop_and_no_water(self):
        answer = checked_answer(
            "పొలంలో కందకాలు తవ్వండి. కొద్దిగా నీరు పెట్టండి. నేల తేమ చూడండి.",
            "సజ్జ పూత దశలో ఉంది.", [], [SOURCES["pearl_millet"]], NANDYAL,
        )
        self.assertNotIn("తవ్వండి", answer.reply)
        self.assertNotIn("నీరు పెట్టండి", answer.reply)
        self.assertIn("వేర్లను కదపకుండా", answer.reply)
        red_gram = checked_answer(
            "వర్షపు నీరు నిలిచి ఉండేలా కందకాలు చేయండి.",
            "కంది కాయలు నిండుతున్నాయి.", [], [SOURCES["red_gram_water"]], KURNOOL,
        )
        self.assertNotIn("కందకాలు చేయండి", red_gram.reply)

    def test_live_regression_set_covers_realistic_questions(self):
        self.assertGreaterEqual(len(CASES), 15)
        self.assertEqual(len({case[0] for case in CASES}), len(CASES))
        self.assertTrue(all(case[1] and case[3] and case[4] for case in CASES))


class AgricultureRouteTests(unittest.TestCase):
    def test_text_only_referral_skips_speech_synthesis(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "RAITHUVOICE_LOCAL_AI": "1",
            "RAITHUVOICE_DB_PATH": str(Path(tmp) / "test.sqlite3"),
        }), TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client, patch("backend.routes.assistant.speech_audio") as audio:
            client.post("/api/farm/session").raise_for_status()
            reply = client.post("/api/v1/farm/assistant/turn", json={
                "message": "Which fungicide should I spray on groundnut?", "reply_language": "en-IN", "narrate": False,
            }).raise_for_status().json()
            self.assertEqual(reply["sources"][0]["id"], "ap_kvk")
            self.assertIsNone(reply["audio_base64"])
            audio.assert_not_called()

    def test_assistant_loads_owned_profile_and_returns_references(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "RAITHUVOICE_LOCAL_AI": "1",
            "RAITHUVOICE_DB_PATH": str(Path(tmp) / "test.sqlite3"),
        }), TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
            client.post("/api/farm/session").raise_for_status()
            profile = {"name": "Test", **KURNOOL}
            client.put("/api/farm/profile", json=profile).raise_for_status()
            with patch("backend.routes.assistant.extract_intent", return_value=ExtractedIntent(action="general")), patch(
                "backend.routes.assistant.farm_advice", return_value=AgriculturalAdvice(
                    reply="నేల తడి చూడండి.", sources=[SOURCES["red_gram_water"].reference],
                ),
            ) as advice, patch("backend.routes.assistant.speech_audio", return_value=b"fixture"):
                response = client.post("/api/farm/assistant/turn", json={
                    "message": "నేల తడిగా ఉంది. నీరు పెట్టాలా?", "context": ["కంది పూత దశలో ఉంది."],
                })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["kind"], "advice")
            self.assertEqual(response.json()["sources"][0]["id"], "red_gram_water")
            self.assertEqual(advice.call_args.args[1], profile)
            self.assertEqual(advice.call_args.args[2], ["కంది పూత దశలో ఉంది."])
