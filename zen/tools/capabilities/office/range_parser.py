"""Explicit A1 area parsing and formula reference translation for row/column edits.

Areas are caller literals: comma-separated rectangles, optional single-quoted
sheet names (``'Q1 Data'!B2:C9,D1``). Nothing here interprets prose or chooses a
range. Formula translation follows spreadsheet semantics for structural edits:
inserted rows/columns move every reference, deleted ones become ``#REF!``.
"""
import re

from openpyxl.utils.cell import column_index_from_string, get_column_letter, range_boundaries

from .documents import DocumentError

_SHEET = r"(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)"
_RECT = r"\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(?::\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?"
AREA_PATTERN = rf"^(?:{_SHEET}!)?{_RECT}(?:,(?:{_SHEET}!)?{_RECT})*$"
_AREA_RE = re.compile(
    rf"^(?:(?P<sheet>{_SHEET})!)?(?P<a>\$?[A-Z]{{1,3}}\$?[1-9][0-9]{{0,6}})"
    rf"(?::(?P<b>\$?[A-Z]{{1,3}}\$?[1-9][0-9]{{0,6}}))?$")
_REF_RE = re.compile(
    rf"(?<![A-Za-z0-9_.$])(?:(?P<sheet>{_SHEET})!)?"
    r"(?P<ca>\$?)(?P<col1>[A-Z]{1,3})(?P<ra>\$?)(?P<row1>[1-9][0-9]{0,6})"
    r"(?::(?P<cb>\$?)(?P<col2>[A-Z]{1,3})(?P<rb>\$?)(?P<row2>[1-9][0-9]{0,6}))?"
    r"(?![A-Za-z0-9_(])")
MAX_AREAS = 24
MAX_CELLS = 100000


def _split(text):
    parts = []
    start = 0
    quoted = False
    for index, char in enumerate(text):
        if char == "'":
            quoted = not quoted
        elif char == ',' and not quoted:
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return parts


def parse_areas(text, default_sheet):
    """Return ``[(sheet_title, (min_col, min_row, max_col, max_row)), ...]``."""
    if not isinstance(text, str) or re.fullmatch(AREA_PATTERN, text) is None:
        raise DocumentError('Expected explicit A1 rectangles, comma separated')
    parts = _split(text)
    if not 1 <= len(parts) <= MAX_AREAS:
        raise DocumentError('Area list is too long')
    areas = []
    total = 0
    for part in parts:
        match = _AREA_RE.fullmatch(part.strip())
        if match is None:
            raise DocumentError('Invalid A1 rectangle: '+part)
        prefix = match.group('sheet')
        sheet = default_sheet if prefix is None else (
            prefix[1:-1].replace("''", "'") if prefix.startswith("'") else prefix)
        bounds = range_boundaries(match.group('a') + (':'+match.group('b') if match.group('b') else ''))
        if None in bounds:
            raise DocumentError('Bounded explicit A1 rectangle required')
        min_col, min_row, max_col, max_row = bounds
        total += (max_col-min_col+1)*(max_row-min_row+1)
        if total > MAX_CELLS:
            raise DocumentError('Area list exceeds the cell limit')
        areas.append((sheet, (min_col, min_row, max_col, max_row)))
    return areas


def rect_reference(rect):
    min_col, min_row, max_col, max_row = rect
    return f'{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{max_row}'


def _move(index, start, amount):
    return index + amount if index >= start else index


def _delete_interval(begin, end, start, amount):
    """Return the surviving interval after deleting ``start .. start+amount-1``."""
    stop = start + amount - 1
    if end < start:
        return begin, end
    if begin > stop:
        return begin - amount, end - amount
    first = begin if begin < start else start
    last = end - amount if end > stop else start - 1
    return None if last < first else (first, last)


def _shift_reference(match, owner_sheet, target_sheet, axis, start, amount, deleting):
    prefix = match.group('sheet')
    if prefix is not None:
        sheet = prefix[1:-1].replace("''", "'") if prefix.startswith("'") else prefix
        if sheet.casefold() != target_sheet.casefold():
            return match.group(0)
    elif owner_sheet.casefold() != target_sheet.casefold():
        return match.group(0)
    head = match.group(0)[:match.start('ca')-match.start(0)]
    col1, row1 = match.group('col1'), int(match.group('row1'))
    col2 = match.group('col2')
    row2 = int(match.group('row2')) if match.group('row2') else row1
    col2 = col2 or col1
    if axis == 'row':
        first, last = row1, row2
    else:
        first, last = column_index_from_string(col1), column_index_from_string(col2)
    if deleting:
        adjusted = _delete_interval(first, last, start, amount)
    else:
        adjusted = (_move(first, start, amount), _move(last, start, amount))
    if adjusted is None:
        return '#REF!'
    begin, end = adjusted
    if axis == 'row':
        result = head + match.group('ca') + col1 + match.group('ra') + str(begin)
        if match.group('col2') is not None:
            result += ':' + match.group('cb') + col2 + match.group('rb') + str(end)
        return result
    begin, end = get_column_letter(begin), get_column_letter(end)
    result = head + match.group('ca') + begin + match.group('ra') + str(row1)
    if match.group('col2') is not None:
        result += ':' + match.group('cb') + end + match.group('rb') + match.group('row2')
    return result


def shift_formula(formula, owner_sheet, target_sheet, axis, start, amount, deleting):
    """Translate every A1 reference in one formula for a structural edit."""
    if axis not in {'row', 'column'}:
        raise DocumentError('Structural axis must be row or column')
    if not isinstance(formula, str) or not formula.startswith('='):
        return formula
    chunks = re.split(r'("[^"]*")', formula)
    for index in range(0, len(chunks), 2):
        chunks[index] = _REF_RE.sub(
            lambda match: _shift_reference(match, owner_sheet, target_sheet, axis, start, amount, deleting),
            chunks[index])
    return ''.join(chunks)


def shift_workbook_formulas(workbook, target_sheet, axis, start, amount, deleting):
    """Translate formula cells on every sheet; returns the number changed."""
    changed = 0
    for sheet in workbook.worksheets:
        for cell in list(sheet._cells.values()):
            value = cell.value
            if not isinstance(value, str) or not value.startswith('='):
                continue
            updated = shift_formula(value, sheet.title, target_sheet, axis, start, amount, deleting)
            if updated != value:
                cell.value = updated
                changed += 1
    return changed
