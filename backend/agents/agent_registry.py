"""Central catalog of agents. Only implemented capabilities are enabled."""
from .base_agent import BaseAgent

AGENTS = {
    'research': {'name': 'Research Agent', 'description': 'Web research and reports', 'enabled': True, 'tools': ['LangChain', 'Tavily']},
    'coding': {'name': 'Coding Agent', 'description': 'Explain, write and review code', 'enabled': True, 'tools': []},
    'document': {'name': 'Document Agent', 'description': 'Document intelligence', 'enabled': False, 'tools': ['RAG']},
    'data': {'name': 'Data Analyst Agent', 'description': 'CSV and Excel analysis', 'enabled': True, 'tools': ['Pandas', 'Plotly']},
    'email': {'name': 'Email Agent', 'description': 'Generate, review and send emails with recipient history', 'enabled': True, 'tools': []},
    'automation': {'name': 'Automation Agent', 'description': 'Multi-step workflows', 'enabled': True, 'tools': []},
    'github': {'name': 'GitHub Agent', 'description': 'Repository intelligence', 'enabled': False, 'tools': ['GitHub']},
    'sql': {'name': 'SQL Agent', 'description': 'Generate and explain SQL queries', 'enabled': True, 'tools': []},
}

INSTRUCTIONS = {
    'coding': 'You are a coding assistant. Explain code clearly, suggest safe fixes and use Markdown code blocks. Do not claim to have executed or inspected code unless evidence is supplied.',
    'email': 'You draft and revise emails. Do not invent facts or recipients. You cannot access inboxes or send emails. Provide a clear subject and body when appropriate.',
    'sql': 'You explain and draft SQL queries. Ask for the database dialect and schema when needed. Prefer read-only examples. Warn about destructive statements. You cannot connect to or execute queries against a database.',
}


def list_agents():
    return [{'id': key, **{**value, 'tools': list(value['tools'])}} for key, value in AGENTS.items()]


def get_agent(agent_id):
    if not isinstance(agent_id, str) or agent_id not in AGENTS:
        raise ValueError('Unknown agent')
    entry = AGENTS[agent_id]
    if not entry['enabled']:
        raise ValueError('This agent is not implemented yet')
    if agent_id == 'data':
        raise ValueError('Use the dataset upload endpoints for Data Analyst')
    if agent_id == 'research':
        from .research_agent import ResearchAgent
        return ResearchAgent()
    if agent_id == 'automation':
        from .automation_agent import AutomationAgent
        return AutomationAgent()
    if agent_id == 'email':
        from .email_agent import EmailAgent
        return EmailAgent()
    return BaseAgent(entry['name'], INSTRUCTIONS[agent_id])
