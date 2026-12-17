"""Staged metering for synchronous authenticated direct AI calls."""
import os
from services.token_agent_gateway import token_agent_scope, metered_agent_generate
from services.token_quota import QuotaDenied


def metered_request_generate(client, *, feature, model, contents, config):
    # Preserve exact legacy behavior while the direct-call pilot is off.
    if os.getenv('NEXUS_TOKEN_DIRECT_PILOT', 'false').lower() != 'true':
        from services.token_quota import require_unmetered_allowed
        require_unmetered_allowed()
        return client.models.generate_content(model=model, contents=contents, config=config)
    # Both pilots must be active: never silently bypass the shared gateway.
    if os.getenv('NEXUS_TOKEN_AGENT_PILOT', 'false').lower() != 'true':
        raise QuotaDenied('Shared token pilot must be enabled for direct AI calls')
    from flask import has_request_context
    from flask_login import current_user
    if not has_request_context() or not current_user.is_authenticated:
        raise QuotaDenied('Authenticated AI token owner unavailable')
    from core.model_router import provider_model_id, explicit_thinking_level
    from google.genai import types
    if isinstance(config, dict):
        config = types.GenerateContentConfig(**config)
    level = explicit_thinking_level(model)
    if level is not None:
        config = config.model_copy(update={'thinking_config': types.ThinkingConfig(thinking_level=level)})
    with token_agent_scope(int(current_user.id), feature):
        return metered_agent_generate(client, agent_name=feature, model=model,
                                      provider_model=provider_model_id(model), contents=contents, config=config)
