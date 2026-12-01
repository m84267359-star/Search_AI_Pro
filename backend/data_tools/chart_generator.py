import plotly.express as px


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
