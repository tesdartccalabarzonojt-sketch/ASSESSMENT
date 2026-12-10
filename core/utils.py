import csv
import io
from datetime import datetime
from openpyxl import load_workbook


def normalize_header(value):
    cleaned = ''.join(ch.lower() if ch.isalnum() else ' ' for ch in str(value or ''))
    return ' '.join(cleaned.split())


def read_tabular_upload(uploaded_file):
    name = (uploaded_file.name or '').lower()
    data = uploaded_file.read()
    if name.endswith('.csv'):
        text = data.decode('utf-8-sig', errors='ignore')
        reader = csv.reader(io.StringIO(text))
        rows = [list(r) for r in reader]
        return rows
    wb = load_workbook(io.BytesIO(data), data_only=True)
    ws = wb.active
    rows = []
    for row in ws.iter_rows(values_only=True):
        rows.append([('' if v is None else v) for v in row])
    return rows


def find_col(headers, *patterns):
    norm = [normalize_header(h) for h in headers]
    for i, h in enumerate(norm):
        for p in patterns:
            if p in h:
                return i
    return None


def cell(row, idx):
    if idx is None or idx >= len(row):
        return ''
    v = row[idx]
    if v is None:
        return ''
    if isinstance(v, datetime):
        return v.strftime('%Y-%m-%d %H:%M')
    return str(v).strip()


def parse_status(value):
    s = normalize_header(value)
    if not s:
        return 'scheduled'
    if 'ongoing' in s or 'progress' in s:
        return 'ongoing'
    if 'not yet' in s or 'nyc' in s:
        return 'not_yet_competent'
    if 'competent' in s or 'passed' in s or 'complete' in s or 'certif' in s:
        return 'competent'
    if 'compliance' in s:
        return 'for_compliance'
    if 'cancel' in s:
        return 'cancelled'
    if 'absent' in s or 'no show' in s:
        return 'no_show'
    if 'schedule' in s or 'pending' in s or 'admission' in s:
        return 'scheduled'
    return 'scheduled'
