import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.models.agriculture import AgriculturalAdvice
from backend.models.assistant import ExtractedIntent
from backend.services.agriculture_sources import SOURCES
from backend.services.agricultural_guidance import checked_answer, prompt_messages, source_set
from backend.services.sarvam_chat import generate_advice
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
    def test_assistant_loads_owned_profile_and_returns_references(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "RAITHUVOICE_DB_PATH": str(Path(tmp) / "test.sqlite3"),
        }), TestClient(app) as client:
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
