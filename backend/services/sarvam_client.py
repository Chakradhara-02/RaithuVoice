import os
from functools import lru_cache

from sarvamai import SarvamAI


class SarvamNotConfigured(Exception):
    pass


@lru_cache(maxsize=1)
def get_client() -> SarvamAI:
    key = os.getenv("SARVAM_API_KEY", "").strip()
    if not key:
        raise SarvamNotConfigured
    return SarvamAI(api_subscription_key=key, timeout=25.0)
