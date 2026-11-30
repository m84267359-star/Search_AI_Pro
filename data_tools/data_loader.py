from pathlib import Path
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
