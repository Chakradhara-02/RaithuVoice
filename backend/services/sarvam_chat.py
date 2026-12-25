from backend.models.agriculture import AgriculturalAdvice
from backend.services.agricultural_guidance import checked_answer, direct_guidance, prompt_messages, source_set
from backend.services.sarvam_client import get_client

MODEL = "sarvam-105b-conversations"


class EmptyChatReply(Exception):
    pass


def generate_reply(message: str) -> str:
    return generate_advice(message).reply


def generate_advice(
    message: str, profile: dict | None = None, context: list[str] | None = None,
) -> AgriculturalAdvice:
    direct = direct_guidance(message)
    if direct is not None:
        return direct
    history = (context or [])[-3:]
    evidence = source_set(message, history, profile)
    system, user = prompt_messages(message, history, profile, evidence)
    response = get_client().chat.completions(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
        max_tokens=480,
        stream=False,
        request_options={"max_retries": 0},
    )
    content = response.choices[0].message.content if response.choices else None
    if not content or not content.strip():
        raise EmptyChatReply
    return checked_answer(content.strip(), message, history, evidence, profile)
