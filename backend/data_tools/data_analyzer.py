import json


def analyze_dataset(df):
    numeric = df.select_dtypes(include='number')
    stats = numeric.describe().to_json() if len(numeric.columns) else '{}'
    return {'rows': len(df), 'columns': len(df.columns),
            'column_names': [str(c) for c in df.columns],
            'missing_values': int(df.isna().sum().sum()),
            'missing_by_column': {str(k): int(v) for k,v in df.isna().sum().items()},
            'duplicate_rows': int(df.duplicated().sum()),
            'statistics': json.loads(stats)}
