"""Opt-in chat pilot. Keep global enforcement disabled until every caller is integrated."""
import os
from services.token_quota import TokenService, QuotaDenied, chat_test_enabled
from services.token_estimation import reservation_estimate, usage_total


def metered_chat_stream(client, *, user_id, model, provider_model, contents,
                        config, input_text, has_image=False, service=None):
    # Pilot opt-in preserves legacy/test databases until schema migration is wired.
    pilot = (os.getenv('NEXUS_TOKEN_CHAT_PILOT', 'false').lower() == 'true'
             or chat_test_enabled(user_id))
    if not pilot and service is None:
        from services.token_quota import require_unmetered_allowed
        require_unmetered_allowed()
        yield from client.models.generate_content_stream(model=provider_model, contents=contents, config=config)
        return
    service = service if service is not None else TokenService()
    bound = reservation_estimate(contents, config, input_text=input_text, has_image=has_image)
    rid = service.reserve(user_id, 'chat', model, bound)
    stream = None
    complete = False
    actual = None
    try:
        stream = client.models.generate_content_stream(model=provider_model, contents=contents, config=config)
        for chunk in stream:
            usage = getattr(chunk, 'usage_metadata', None)
            if usage is not None:
                actual = usage_total(usage)
            yield chunk
        complete = True
    finally:
        try:
            close = getattr(stream, 'close', None)
            if callable(close):
                close()
        finally:
            # Interrupted calls and provider errors may still incur usage.
            service.settle(rid, actual if complete else None)
