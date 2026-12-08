"""Bounded AI and public web search workflow nodes."""
import json
from urllib.parse import urlsplit
from workflows.data_mapper import map_parameters

ALLOWED_AGENTS = {"research", "coding", "email", "sql"}
AI_NODES = {"agent", "search"}


def validate_ai_node(kind, config):
    if kind == "agent":
        from core.model_router import MODEL_LABELS
        if config.get("agent") not in ALLOWED_AGENTS:
            raise ValueError("Select a supported AI agent.")
        if config.get("model", "auto") not in MODEL_LABELS:
            raise ValueError("Invalid model selection.")
        if config.get("input_source", "previous") not in ("previous", "trigger", "none"):
            raise ValueError("Invalid agent input source.")
        text = config.get("prompt", "")
        maximum = 8000
    else:
        if str(config.get("limit", "3")) not in ("3", "5", "10"):
            raise ValueError("Select 3, 5 or 10 search results.")
        text = config.get("query", "")
        maximum = 400
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= maximum:
        raise ValueError("Enter a valid prompt or search query.")


def mapped_text(text, previous, maximum):
    text = map_parameters(text, previous)
    if not isinstance(text, str):
        text = json.dumps(text, ensure_ascii=False, allow_nan=False)
    if not 1 <= len(text.strip()) <= maximum:
        raise ValueError("Resolved prompt or query exceeds its limit or is empty.")
    return text.strip()


def safe_sources(previous):
    result = []
    sources = previous.get("sources", [])
    if not isinstance(sources, list):
        return result
    for source in sources[:10]:
        if not isinstance(source, dict):
            continue
        url = source.get("url", "")
        if not isinstance(url, str) or len(url) > 2000:
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
                continue
        except ValueError:
            continue
        result.append({"title": str(source.get("title", ""))[:200], "url": url})
    return result


def execute_ai_node(kind, config, previous, trigger_input=None):
    validate_ai_node(kind, config)
    if kind == "search":
        from services.web_search import search_web
        query = mapped_text(config["query"], previous, 400)
        context, sources = search_web(query, limit=int(config.get("limit", "3")))
        return {"answer": context[:20000], "sources": safe_sources({"sources": sources}), "query": query}

    from agents.agent_registry import get_agent
    from agents.base_agent import BaseAgent
    mode = config.get("input_source", "previous")
    selected = previous if mode == "previous" else trigger_input if mode == "trigger" else {}
    if not isinstance(selected, dict):
        raise ValueError("Selected input is not available.")
    # Mapping uses the selected source. Unmapped context remains untrusted reference data.
    prompt = mapped_text(config["prompt"], selected, 8000)
    context = json.dumps(selected, ensure_ascii=False, allow_nan=False)[:20000] if selected else ""
    agent = get_agent(config["agent"])
    model = config.get("model", "auto")
    if config["agent"] == "research" and context:
        # Use connected evidence rather than sending it to a second search provider.
        result = BaseAgent.run(agent, prompt, model=model, context=context)
    else:
        result = agent.run(prompt, model=model, context=context)
    if not isinstance(result, dict) or not isinstance(result.get("answer"), str):
        raise RuntimeError("Invalid agent output.")
    sources = safe_sources(result) or safe_sources(selected)
    if sources:
        result["sources"] = sources
    return result
