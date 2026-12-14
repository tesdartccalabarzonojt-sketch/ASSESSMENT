import csv
import io
from datetime import datetime
from openpyxl import load_workbook


def normalize_header(value):
    cleaned = ''.join(ch.lower() if ch.isalnum() else ' ' for ch in str(value or ''))
    return ' '.join(cleaned.split())


def _read_csv(data):
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('cp1252', errors='ignore')
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=',;\t|')
        reader = csv.reader(io.StringIO(text), dialect)
    except csv.Error:
        reader = csv.reader(io.StringIO(text))
    return [list(row) for row in reader]


def _read_xls(data):
    import xlrd

    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)
    rows = []
    for r in range(sheet.nrows):
        row = []
        for c in range(sheet.ncols):
            value = sheet.cell(r, c)
            if value.ctype == xlrd.XL_CELL_DATE:
                try:
                    row.append(xlrd.xldate.xldate_as_datetime(value.value, book.datemode))
                except Exception:
                    row.append(value.value)
            else:
                row.append(value.value)
        rows.append(row)
    return rows


def read_tabular_upload(uploaded_file):
    """Read a CSV, .xlsx, or legacy .xls upload into a list of rows."""
    name = (uploaded_file.name or '').lower()
    data = uploaded_file.read()
    if not data:
        raise ValueError('The selected file is empty.')

    if name.endswith('.csv'):
        return _read_csv(data)

    xlsx_magic = data[:2] == b'PK'
    xls_magic = data[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'

    if xls_magic or (name.endswith('.xls') and not xlsx_magic):
        try:
            return _read_xls(data)
        except ImportError as exc:
            raise ValueError('Legacy .xls support is not installed. Re-save the file as .xlsx or .csv.') from exc
        except Exception as exc:
            raise ValueError('This .xls file could not be read. Re-save it as .xlsx or .csv and try again.') from exc

    try:
        wb = load_workbook(io.BytesIO(data), data_only=True)
    except Exception as exc:
        raise ValueError('This is not a valid Excel workbook. Use .xlsx, .xls, or .csv.') from exc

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
