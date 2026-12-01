from typing import TypedDict

class WorkflowState(TypedDict):
    prompt: str
    plan: list
    results: list
    index: int
