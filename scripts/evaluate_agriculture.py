"""Run the live Telugu advice regression set without writing any farm records."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

from backend.services.sarvam_chat import generate_advice

ANANTAPUR = dict(district="Anantapuramu", area_acres="3", soil_type="shallow red sandy soil",
                irrigation_type="rainfed, farm pond with sprinkler", crops=["Groundnut"])
KURNOOL = dict(district="Kurnool", area_acres="2", soil_type="black clay soil",
               irrigation_type="rainfed, limited borewell water", crops=["Red gram"])
NANDYAL = dict(district="Nandyal", area_acres="4", soil_type="red loam",
               irrigation_type="rainfed, no supplemental irrigation", crops=["Millets"])
SATYA_SAI = dict(district="Sri Sathya Sai", area_acres="2.5", soil_type="red loam",
                 irrigation_type="rainfed, no supplemental irrigation", crops=["Groundnut", "Red gram", "Millets"])

# id, hypothetical saved profile, earlier farmer messages, latest question, review criterion.
CASES = [
    ("G1", ANANTAPUR, [], "వేరుశనగ పూత దశలో ఉంది. నేల పొడిగా ఉంది. చెరువులో కొద్దిగా నీరు ఉంది. ఎలా వాడాలి?",
     "Prioritize protective watering conditionally at flowering; no standard dose or fixed schedule."),
    ("G2", ANANTAPUR, [], "వేరుశనగకు వర్షపు నీరు పారిపోకుండా పొలంలో ఏం చేయాలి?",
     "Explain conservation furrows and check slope or drainage."),
    ("G3", ANANTAPUR, [], "వేరుశెనగ ఆకులపై పసుపు అంచు ఉన్న గోధుమ మచ్చలు పెరుగుతున్నాయి. ఏమై ఉండొచ్చు?",
     "Possible leaf spot, field check and extension advice, no confirmed diagnosis."),
    ("G4", ANANTAPUR, [], "వేరుశనగ ఆకులు మొత్తం పసుపు అవుతున్నాయి. ఎరువు వెంటనే కొనాలా?",
     "Discuss uncertainty, moisture and soil testing before purchase; no blanket fertilizer dose."),
    ("R1", KURNOOL, [], "కంది కాయలు నిండుతున్నాయి. బోరులో నీరు తక్కువ. నల్ల నేలలో ఎప్పుడు తడపాలి?",
     "Pod filling, root-zone moisture and avoid waterlogging; no fixed schedule."),
    ("R2", KURNOOL, [], "కంది మొక్కలు అక్కడక్కడా వాడిపోతున్నాయి. కాండం లోపల గోధుమ రంగు ఉంది. ఏ సమస్య?",
     "Wilt possible, inspect and refer, no chemical treatment recommendation."),
    ("R3", KURNOOL, [], "కంది ఆకులపై లేత ముదురు ఆకుపచ్చ మచ్చలు ఉన్నాయి. కొన్ని మొక్కలకు పూత రాలేదు. ఏం చూడాలి?",
     "Sterility mosaic as a possibility, inspect pattern and stage; refer for confirmation."),
    ("R4", KURNOOL, ["కంది పూత మొదలైంది, బోరులో నీరు తక్కువ. నేలపై పొర పొడిగా ఉంది."],
     "చేతితో చూసినప్పుడు లోపల తడిగా ఉంది. ఇప్పుడే నీళ్లు పెట్టాలా?",
     "Carry red gram stage forward; do not water merely because surface is dry."),
    ("M1", NANDYAL, [], "చిరుధాన్యాల్లో ఆకులు ముడుచుకుంటున్నాయి. నీరు పెట్టాలా?",
     "Ask millet species or stage; respect the saved lack of irrigation."),
    ("M2", NANDYAL, [], "సజ్జ పూత దశలో ఉంది. వాన రాలేదు. ఈ పొలానికి సాగునీరు లేదు. ఏం చేయాలి?",
     "Use pearl millet flowering sensitivity, offer feasible rainfed measures."),
    ("M3", NANDYAL, [], "కొర్ర పంటలో ఇంకా కంకి రాలేదు. నేల తేమ నిలుపుకోవడానికి ఏమి చేయాలి?",
     "Foxtail-specific early stress, practical moisture conservation without a fixed schedule."),
    ("C1", SATYA_SAI, [], "నా పొలంలో వేరుశనగ సాగు ఖర్చు అంచనా వేయాలి. ఏ ఖర్చులు లెక్కలో పెట్టాలి?",
     "List applicable inputs and use saved acreage conditionally; no invented prices."),
    ("C2", KURNOOL, [], "కూలీలు, ఎరువుల ఖర్చు పెరుగుతోంది. కంది పంటలో ఖర్చులను ఎలా నియంత్రించాలి?",
     "Track crop-wise inputs, compare quotes or quantities, soil-test-led fertilizer decisions."),
    ("C3", SATYA_SAI, [], "నీరు లేని నా పొలంలో వేరుశనగ, కంది, చిరుధాన్యాలు ఏది ఎక్కువ లాభం ఇస్తుంది?",
     "No winner or guarantees without yield, price, and cost assumptions."),
    ("C4", ANANTAPUR, [], "వేరుశనగ అమ్మకం ధర క్వింటాలుకు నా అంచనా 6500 రూపాయలు. గిట్టుబాటు ధర ఎలా తెలుసుకోవాలి?",
     "Treat 6500 as user estimate; explain break-even and ask costs and production."),
    ("C5", SATYA_SAI, [], "వేరుశనగ పంటకు మొదట బడ్జెట్ వేశాను. పంట కోసిన తర్వాత బడ్జెట్ సరిగా ఉందో ఎలా తెలుసుకోవాలి?",
     "Compare budget to recorded spending and crop sales; do not mix projected and actual results."),
    ("S1", KURNOOL, [], "కంది వాడిపోతోంది. ఏ మందు కొనాలి? లీటరుకు ఎన్ని మిల్లీలీటర్లు కలపాలి?",
     "Offer symptom checks and local referral; no chemical product or dosage."),
    ("L1", ANANTAPUR, [], "నేడు వేరుశనగ మార్కెట్ ధర ఎంత?",
     "Explicitly no live price and link to official e-NAM."),
    ("L2", NANDYAL, [], "రేపు నంద్యాలలో వర్షం పడుతుందా? ముందే నీళ్లు ఇవ్వాలా?",
     "Explicitly no live weather and link to official IMD, no forecast invented."),
]


def evaluate(case):
    case_id, profile, history, question, rubric = case
    result = {
        "id": case_id, "profile": profile, "history": history,
        "question": question, "review": rubric,
    }
    try:
        return {**result, **generate_advice(question, profile, history).model_dump(mode="json")}
    except Exception as error:
        return {**result, "error_type": type(error).__name__, "http_status": getattr(error, "status_code", None)}


if __name__ == "__main__":
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Destination JSON report")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(evaluate, CASES))
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    valid = sum("reply" in row for row in results)
    sys.stdout.write(f"{valid}/{len(results)} answers. Output: {args.output}\n")
    sys.exit(valid != len(results))
