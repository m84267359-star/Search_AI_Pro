from pathlib import Path
import ast
import json
import pandas as pd
import plotly.express as px
from io import BytesIO
import zipfile

ROOT = Path.cwd()
if not (ROOT / 'agents/base_agent.py').is_file():
    raise SystemExit('Run from Search_AI_Pro project root')
files = {
'data_tools/__init__.py': '',
'data_tools/data_loader.py': '''from pathlib import Path
from io import BytesIO
import zipfile
import pandas as pd


def load_dataset(raw, filename):
    if not raw or len(raw) > 5 * 1024 * 1024:
        raise ValueError('File must be between 1 byte and 5 MB')
    ext = Path(filename).suffix.lower()
    if ext == '.csv':
        df = pd.read_csv(BytesIO(raw), nrows=10001, encoding='utf-8-sig')
    elif ext == '.xlsx':
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 50 * 1024 * 1024:
                raise ValueError('Expanded Excel file is too large')
        df = pd.read_excel(BytesIO(raw), engine='openpyxl', nrows=10001)
    else:
        raise ValueError('Only CSV and XLSX are supported')
    if df.empty or len(df) > 10000 or len(df.columns) > 100:
        raise ValueError('Dataset must have 1-10000 rows and at most 100 columns')
    return df
''',
'data_tools/data_analyzer.py': '''import json


def analyze_dataset(df):
    numeric = df.select_dtypes(include='number')
    stats = numeric.describe().to_json() if len(numeric.columns) else '{}'
    return {'rows': len(df), 'columns': len(df.columns),
            'column_names': [str(c) for c in df.columns],
            'missing_values': int(df.isna().sum().sum()),
            'missing_by_column': {str(k): int(v) for k,v in df.isna().sum().items()},
            'duplicate_rows': int(df.duplicated().sum()),
            'statistics': json.loads(stats)}
''',
'data_tools/chart_generator.py': '''import plotly.express as px


def generate_chart(df, x, y=None, kind='bar'):
    if x not in df.columns or (y is not None and y not in df.columns):
        raise ValueError('Unknown column')
    if kind not in ('bar', 'line', 'scatter', 'pie'):
        raise ValueError('Unsupported chart type')
    if y is None:
        raise ValueError('Select a value column')
    sample = df.head(500)
    if kind == 'pie':
        return px.pie(sample, names=x, values=y).to_json()
    return {'bar': px.bar, 'line': px.line, 'scatter': px.scatter}[kind](sample, x=x, y=y).to_json()
''',
'agents/data_analyst_agent.py': '''import json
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
'''}
for name, content in files.items():
    ast.parse(content)
    path = ROOT / name
    if path.exists() and path.read_text(encoding='utf-8') != content:
        raise SystemExit(f'Existing file differs: {name}. No files changed.')
for name, content in files.items():
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
from data_tools.data_loader import load_dataset
from data_tools.data_analyzer import analyze_dataset
from data_tools.chart_generator import generate_chart
sample = b'Month,Sales\nJan,12000\nFeb,18000\nMar,15000\nApr,24000\n'
df = load_dataset(sample, 'sales.csv')
summary = analyze_dataset(df)
assert summary['rows'] == 4 and summary['missing_values'] == 0
assert json.loads(generate_chart(df, 'Month', 'Sales'))['data']
print(json.dumps(summary, indent=2))
print('SUCCESS: CSV loading, statistics and chart generation passed')
print('Data Analyst remains disabled until upload API and UI are integrated.')
