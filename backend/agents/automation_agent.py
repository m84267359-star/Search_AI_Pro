import time
from workflows.task_planner import plan_tasks
from workflows.workflow_graph import build_graph

class AutomationAgent:
    def run(self, prompt):
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 8000:
            raise ValueError('Invalid prompt')
        start = time.monotonic()
        plan, planner = plan_tasks(prompt)
        state = build_graph().invoke({'prompt': prompt, 'plan': plan, 'results': [], 'index': 0}, config={'recursion_limit': 10})
        results = state['results']
        calls = [planner] + [r for r in results if r.get('agent_id') != 'mcp']
        models = sorted({r['model'] for r in calls})
        def total(key):
            values = [r.get(key) for r in calls]
            return sum(v for v in values if v is not None) if all(v is not None for v in values) else None
        sections = ['# Workflow results']
        for i, r in enumerate(results, 1):
            sections.append(f"## Step {i}: {r['agent']}\n\n{r['answer']}")
            if r.get('sources'):
                sections.append('Sources:\n' + '\n'.join(str(s.get('url', '')) for s in r['sources']))
        return {'agent': 'Automation Agent', 'model': models[0] if len(models)==1 else 'multiple', 'models': models, 'answer': '\n\n'.join(sections), 'input_tokens': total('input_tokens'), 'output_tokens': total('output_tokens'), 'thinking_tokens': total('thinking_tokens'), 'steps': results, 'plan': plan, 'elapsed_seconds': round(time.monotonic()-start, 2), 'planner_usage': {k: planner.get(k) for k in ('model','input_tokens','output_tokens','thinking_tokens')}}
