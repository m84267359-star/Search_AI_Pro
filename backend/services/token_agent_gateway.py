"""Staged BaseAgent metering. Do not enable global enforcement before all callers are covered."""
import os
from contextlib import contextmanager
from contextvars import ContextVar
from services.token_quota import TokenService, QuotaDenied
from services.token_estimation import reservation_estimate, usage_total

_owner = ContextVar('nexus_token_agent_owner', default=None)


@contextmanager
def token_agent_scope(user_id, feature):
    # Call only from authenticated routes or server-owned job records, never request JSON.
    if type(user_id) is not int or not 0 < user_id < 2**63:
        raise ValueError('Invalid AI token owner')
    if not isinstance(feature, str) or not 1 <= len(feature) <= 100:
        raise ValueError('Invalid AI feature')
    previous = _owner.get()
    if previous is not None and previous[0] != user_id:
        raise QuotaDenied('AI token owner mismatch')
    token = _owner.set((user_id, feature))
    try:
        yield
    finally:
        _owner.reset(token)


# NEXUS_WORKFLOW_BUDGET_V1
def workflow_budget_enabled():
    owner = _owner.get()
    return (owner is not None and owner[1] == 'visual_workflow'
            and os.getenv('NEXUS_WORKFLOW_BUDGET_OPTIMIZATION', 'false').lower() == 'true'
            and workflow_pilot_owner(owner[0]))


def workflow_pilot_owner(uid):
    from services.token_quota import workflow_test_enabled
    return workflow_test_enabled(uid)


def metered_agent_generate(client, *, agent_name, model, provider_model, contents, config, service=None):
    pilot = os.getenv('NEXUS_TOKEN_AGENT_PILOT', 'false').lower() == 'true'
    from services.token_quota import workflow_test_enabled
    owner = _owner.get()
    scoped = (
        owner is not None
        and owner[1] == 'visual_workflow'
        and workflow_test_enabled(owner[0])
    )
    if not pilot and not scoped and service is None:
        from services.token_quota import require_unmetered_allowed
        require_unmetered_allowed()
        return client.models.generate_content(model=provider_model, contents=contents, config=config)
    owner = _owner.get()
    if owner is None:
        # No silent unmetered calls when the BaseAgent pilot is on.
        raise QuotaDenied('AI token owner unavailable; this execution path is not enabled for the pilot')
    uid, feature = owner
    if not isinstance(contents, str):
        raise ValueError('Unsupported agent content for token pilot')
    instruction = getattr(config, 'system_instruction', None) or ''
    output = getattr(config, 'max_output_tokens', None)
    if not isinstance(instruction, str) or type(output) is not int or output <= 0:
        raise ValueError('Invalid agent token reservation configuration')
    bound = reservation_estimate(contents, config)
    label = (feature + ':' + str(agent_name))[:100]
    service = service if service is not None else TokenService()
    rid = service.reserve(uid, label, model, bound)
    if scoped and rid is None:
        raise QuotaDenied('Workflow token reservation unavailable')
    actual = None
    try:
        result = client.models.generate_content(model=provider_model, contents=contents, config=config)
        actual = usage_total(getattr(result, 'usage_metadata', None))
        return result
    finally:
        # A provider error or cancellation after dispatch may still consume tokens.
        # Keep reservation pending if settlement itself fails; never retry the provider here.
        try:
            service.settle(rid, actual)
        except Exception as exc:
            raise RuntimeError('AI token settlement failed; reservation requires reconciliation') from exc
