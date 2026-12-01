from langgraph.graph import StateGraph, START, END
from .workflow_state import WorkflowState
from .workflow_executor import execute_step

def build_graph():
    graph = StateGraph(WorkflowState)
    graph.add_node('execute', execute_step)
    graph.add_edge(START, 'execute')
    graph.add_conditional_edges('execute', lambda s: 'execute' if s['index'] < len(s['plan']) else 'finish', {'execute': 'execute', 'finish': END})
    return graph.compile()
