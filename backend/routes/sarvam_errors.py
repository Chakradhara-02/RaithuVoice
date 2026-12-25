from datetime import timezone
from email.utils import format_datetime, parsedate_to_datetime

from fastapi import HTTPException
from sarvamai.core.api_error import ApiError


def sarvam_rate_limit(error: ApiError) -> HTTPException:
    headers = {}
    value = next((value for key, value in (error.headers or {}).items() if key.lower() == "retry-after"), "")
    value = value.strip()
    if value and value.isascii() and len(value) <= 60 and "\r" not in value and "\n" not in value:
        try:
            if not value.isdecimal():
                parsed = parsedate_to_datetime(value)
                if parsed.tzinfo is None:
                    raise ValueError("Retry-After must contain a timezone.")
                value = format_datetime(parsed.astimezone(timezone.utc), usegmt=True)
            headers["Retry-After"] = value
        except (ValueError, OverflowError):
            pass
    return HTTPException(429, "Sarvam's rate limit was reached. Try again shortly.", headers=headers)
