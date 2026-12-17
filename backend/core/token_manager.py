import os
import re

from dotenv import load_dotenv

load_dotenv()


def classify_task(prompt, web_search=False, document=False):

    text = prompt.lower().strip()

    if web_search or document:
        return "coding"

    if re.fullmatch(
        r"(hi|hello|hey|hlo|hye|thanks|thank you|"
        r"good morning|good evening|how are you)[!?. ]*",
        text
    ):
        return "greeting"

    complex_keywords = [
        "system design",
        "architecture",
        "complete project",
        "production ready",
        "detailed analysis",
        "multi agent",
        "step by step implementation"
    ]

    coding_keywords = [
        "python",
        "javascript",
        "flask",
        "fastapi",
        "sql",
        "code",
        "debug",
        "program",
        "function",
        "error",
        "algorithm"
    ]

    if any(word in text for word in complex_keywords):
        return "complex"

    if any(word in text for word in coding_keywords):
        return "coding"

    if len(text.split()) <= 15:
        return "simple"

    return "medium"


def get_output_limit(
    prompt,
    web_search=False,
    document=False
):

    maximum = int(
        os.getenv("MAX_OUTPUT_TOKENS", "4096")
    )

    if os.getenv(
        "TOKEN_OPTIMIZATION", "true"
    ).lower() != "true":
        return maximum

    task = classify_task(
        prompt,
        web_search,
        document
    )

    limits = {
        "greeting": int(
            os.getenv("GREETING_TASK_TOKENS", "128")
        ),
        "simple": int(
            os.getenv("SIMPLE_TASK_TOKENS", "512")
        ),
        "medium": int(
            os.getenv("MEDIUM_TASK_TOKENS", "1024")
        ),
        "coding": int(
            os.getenv("CODING_TASK_TOKENS", "2048")
        ),
        "complex": int(
            os.getenv("COMPLEX_TASK_TOKENS", "4096")
        )
    }

    return min(limits[task], maximum)


def limit_history(messages):

    maximum = int(
        os.getenv("MAX_HISTORY_MESSAGES", "10")
    )

    if maximum <= 0:
        return []

    return messages[-maximum:]


# NEXUS_WORKFLOW_BUDGET_V1
def _original_workflow_request_budget(prompt, context):
    """Keep evidence and complex tasks intact; optimize explicit short requests."""
    import json
    original = get_output_limit(prompt, document=bool(context))
    if os.getenv('TOKEN_OPTIMIZATION', 'true').lower() != 'true':
        return original, context
    # Only remove exact duplicates; never drop other fields or sources.
    if context:
        try:
            data = json.loads(context)
        except (ValueError, TypeError):
            data = None
        if isinstance(data, dict) and set(data) == {'answer'} and data['answer'] == prompt.strip():
            context = ''
    if classify_task(prompt) in ('coding', 'complex'):
        return original, context
    # Explicit bounded requests only. Do not shrink long-form research by default.
    match = re.search(r'\b(?:in|under|within|about|at most|maximum(?: of)?)\s+(\d{1,3})\s+words?\b', prompt, re.I)
    if match and 1 <= int(match.group(1)) <= 100:
        return min(original, get_output_limit('hello') if int(match.group(1)) <= 15 else get_output_limit('what is AI?')), context
    if not context:
        return get_output_limit(prompt), context
    return original, context


# NEXUS_TRIGGER_CONTEXT_V2
def workflow_request_budget(prompt, context):
    import os
    import json

    if os.getenv("TOKEN_OPTIMIZATION", "true").lower() == "true":
        if context and isinstance(prompt, str):
            try:
                data = json.loads(context)
            except (ValueError, TypeError):
                data = None

            if (
                isinstance(data, dict)
                and set(data) == {"answer", "message"}
                and isinstance(data["answer"], str)
                and data["answer"].strip() == prompt.strip()
                and data["message"] == "Workflow started"
            ):
                context = ""

    return _original_workflow_request_budget(prompt, context)
