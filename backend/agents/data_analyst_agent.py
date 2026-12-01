import json
from .base_agent import BaseAgent
from data_tools.data_analyzer import analyze_dataset


class DataAnalystAgent(BaseAgent):
    def __init__(self):
        super().__init__('Data Analyst Agent', 'Explain computed dataset statistics. Do not invent values or claim to have cleaned or modified data. Explain limitations and answer only from the supplied summary.')

    def analyze(self, df, prompt):
        summary = analyze_dataset(df)
        context = json.dumps(summary, ensure_ascii=False)
        if len(context) > 20000:
            raise ValueError('Dataset summary is too large for AI analysis; select fewer columns')
        result = super().run(prompt, context=context)
        return {**result, 'summary': summary}
