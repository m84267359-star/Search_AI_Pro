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
        if config.get("input_source", "previous") not in ("previous", "trigger", "none", "manual"):
            raise ValueError("Invalid agent input source.")
        text = config.get("prompt", "")
        maximum = 8000
    else:
        if str(config.get("limit", "3")) not in ("3", "5", "10"):
            raise ValueError("Select 3, 5 or 10 search results.")
        text = config.get("query", "")
        maximum = 400
    mode = config.get("input_source", "previous")
    allowed = ("previous", "trigger", "none", "manual")
    if mode not in allowed:
        raise ValueError("Invalid input source.")
    if not isinstance(text, str) or len(text.strip()) > maximum:
        raise ValueError("Invalid prompt or search query.")
    if mode in ("none", "manual") and not text.strip():
        raise ValueError("Enter manual input.")


def mapped_text(text, previous, maximum):
    text = map_parameters(text, previous)
    if not isinstance(text, str):
        text = json.dumps(text, ensure_ascii=False, allow_nan=False)
    if not 1 <= len(text.strip()) <= maximum:
        raise ValueError("Resolved prompt or query exceeds its limit or is empty.")
    return text.strip()



def automatic_text(data, maximum):
    if not isinstance(data, dict) or not data:
        raise ValueError("Connected node has no available input.")
    value = data.get("answer", data)
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, allow_nan=False)
    value = value.strip()
    if not value:
        raise ValueError("Connected node output is empty.")
    if len(value) > maximum:
        raise ValueError("Connected input exceeds the allowed length.")
    return value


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
        mode = config.get("input_source", "previous")
        selected = trigger_input if mode == "trigger" else previous
        raw = config.get("query", "")
        if raw.strip():
            query = mapped_text(raw, selected or {}, 400)
        else:
            query = automatic_text(selected, 400)
        context, sources = search_web(query, limit=int(config.get("limit", "3")))
        return {"answer": context[:20000], "sources": safe_sources({"sources": sources}), "query": query}

    from agents.agent_registry import get_agent
    from agents.base_agent import BaseAgent
    mode = config.get("input_source", "previous")
    selected = previous if mode == "previous" else trigger_input if mode == "trigger" else {}
    if not isinstance(selected, dict):
        raise ValueError("Selected input is not available.")
    # Mapping uses the selected source. Unmapped context remains untrusted reference data.
    raw = config.get("prompt", "")
    if raw.strip():
        prompt = mapped_text(raw, selected, 8000)
    elif mode == "previous":
        original = selected.get("query")
        if not isinstance(original, str) or not original.strip():
            original = (trigger_input or {}).get("answer")
        if isinstance(original, str) and original.strip():
            prompt = original.strip()[:8000]
        else:
            prompt = automatic_text(selected, 8000)
    else:
        prompt = automatic_text(selected, 8000)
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
