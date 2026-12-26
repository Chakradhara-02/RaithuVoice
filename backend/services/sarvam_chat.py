import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from backend.models.agriculture import AgriculturalAdvice
from backend.services.agricultural_guidance import checked_answer, direct_guidance, prompt_messages, source_set
from backend.services.sarvam_client import get_client

MODEL = "sarvam-105b-conversations"
ADVICE_TOOL = "answer_from_official_notes"


class GroundedReply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    source_ids: list[str] = Field(max_length=6)


class EmptyChatReply(Exception):
    pass


def generate_reply(message: str) -> str:
    return generate_advice(message).reply


def generate_advice(
    message: str, profile: dict | None = None, context: list[str] | None = None, language: str = "te-IN",
) -> AgriculturalAdvice:
    direct = direct_guidance(message, language)
    if direct is not None:
        return direct
    history = (context or [])[-3:]
    evidence = source_set(message, history, profile)
    system, user = prompt_messages(message, history, profile, evidence)
    if language == "en-IN":
        system = system.replace("simple, conversational Telugu script", "simple, conversational English")
    response = get_client().chat.completions_v2(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        tools=[{"type": "function", "function": {
            "name": ADVICE_TOOL,
            "description": "Return a short grounded reply and IDs of the supplied notes that support it.",
            "parameters": GroundedReply.model_json_schema(),
        }}],
        tool_choice={"type": "function", "function": {"name": ADVICE_TOOL}},
        temperature=0.2,
        max_tokens=480,
        stream=False,
        request_options={"max_retries": 0},
    )
    calls = response.choices[0].message.tool_calls if response.choices else None
    if not calls or len(calls) != 1 or calls[0].function.name != ADVICE_TOOL:
        raise EmptyChatReply
    try:
        answer = GroundedReply.model_validate_json(calls[0].function.arguments)
    except ValidationError:
        raise EmptyChatReply from None
    requested = set(answer.source_ids)
    sources = [item for item in evidence if item.reference.id in requested]
    if not sources or requested.difference(item.reference.id for item in sources) or re.search(
        r"https?://|www\.|\bguarantees? (?:higher |a |your )?(?:yield|profit)\b|హామీ ఇస్తుంది", answer.reply, re.I,
    ):
        reply = ("I don’t have enough verified information for that advice. Which crop and stage are you asking about?"
                 if language == "en-IN" else "ఈ సలహా ఇవ్వడానికి సరిపడా ఆధారం లేదు. ఏ పంట, ఏ దశ గురించి అడుగుతున్నారు?")
        return AgriculturalAdvice(reply=reply)
    return checked_answer(answer.reply, message, history, sources, profile, language)
