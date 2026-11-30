"""Validate and dispatch requests to registered agents."""
from .agent_registry import get_agent

MAX_PROMPT_LENGTH = 8000


def run_agent(agent_id, prompt):
    if not isinstance(agent_id, str) or not agent_id.strip():
        raise ValueError('Agent ID is required')
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= MAX_PROMPT_LENGTH:
        raise ValueError('Prompt must contain 1-8000 characters')
    agent_id = agent_id.strip().lower()
    agent = get_agent(agent_id)
    result = agent.run(prompt.strip())
    return {**result, 'agent_id': agent_id}
