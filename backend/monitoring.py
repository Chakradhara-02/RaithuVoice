import logging
import os

logger = logging.getLogger("uvicorn.error")
sdk = None


def configure_monitoring() -> None:
    global sdk
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn or sdk is not None:
        return
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn, environment=os.getenv("RAITHUVOICE_ENV", "development"),
        default_integrations=False, auto_enabling_integrations=False,
        send_default_pii=False, include_local_variables=False,
        traces_sample_rate=0, max_breadcrumbs=0,
    )
    sdk = sentry_sdk


def observe_server_error(method: str, route: str | None, status: int, request_id: str) -> None:
    if sdk is None:
        return
    try:
        # Send only generated metadata. Do not attach the exception, request, or response.
        sdk.capture_event({
            "message": "RaithuVoice API returned a server error",
            "level": "error",
            "fingerprint": [method, route or "unmatched", str(status)],
            "tags": {"method": method, "route": route or "unmatched", "status": str(status)},
            "extra": {"request_id": request_id},
        })
    except Exception:
        logger.warning("Error monitor failed to queue an event.")


def flush_monitoring() -> None:
    if sdk is not None:
        sdk.flush(timeout=2)
