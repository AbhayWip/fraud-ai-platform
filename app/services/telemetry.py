
import os
from functools import lru_cache
from contextlib import contextmanager

from langfuse import Langfuse

from app.config import get_settings


@lru_cache(maxsize=1)
def get_langfuse():
    settings = get_settings()

    # Do not initialize tracing if credentials are not configured.
    if not settings.langfuse_public_key or not settings.langfuse_secret_key:
        return None

    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_base_url,
    )


@contextmanager
def observe(name: str, input_data: dict | None = None):
    """
    Create a Langfuse observation.

    Only pass explicitly approved, non-sensitive metadata
    in input_data.
    """
    client = get_langfuse()

    if client is None:
        yield None
        return

    with client.start_as_current_observation(
        as_type="span",
        name=name,
        input=input_data or {},
    ) as span:
        try:
            yield span
        except Exception as exc:
            span.update(
                level="ERROR",
                status_message=type(exc).__name__,
            )
            raise


def flush_langfuse():
    client = get_langfuse()
    if client is not None:
        client.flush()


def shutdown_langfuse():
    client = get_langfuse()
    if client is not None:
        client.shutdown()
