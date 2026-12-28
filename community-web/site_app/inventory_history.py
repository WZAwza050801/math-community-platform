"""Read-only comparison of a current catalog and historical UID CSV registers."""

import csv
import hashlib
import io
from collections import Counter
from pathlib import Path
import re

CURRENT = 'current'
DIFFERENCES = 'differences'
RISK = 'risk'
HISTORY_KEYS = (CURRENT, DIFFERENCES, RISK)
UID_COLUMN = '规范题号'
GAP_COLUMN = '相差版本数'
RISK_COLUMN = '首批最高级别'


def _read_register(spec, name, required_columns):
    try:
        source, label = spec
    except (TypeError, ValueError) as error:
        raise ValueError(f'{name} requires a CSV path and label') from error
    label = ' '.join(str(label).split())[:180]
    if not label:
        raise ValueError(f'{name} requires a non-empty label')
    path = Path(source).resolve(strict=True)
    payload = path.read_bytes()
    checksum = hashlib.sha256(payload).hexdigest()
    try:
        text = payload.decode('utf-8-sig')
    except UnicodeDecodeError as error:
        raise ValueError(f'{name} must be UTF-8 CSV') from error
    reader = csv.DictReader(io.StringIO(text, newline=''))
    missing = set(required_columns) - set(reader.fieldnames or ())
    if missing:
        raise ValueError(f"{name} lacks columns: {', '.join(sorted(missing))}")
    rows = {}
    for line_number, row in enumerate(reader, 2):
        uid = (row.get(UID_COLUMN) or '').strip()
        if not uid:
            raise ValueError(f'{name} has an empty UID at line {line_number}')
        if uid in rows:
            raise ValueError(f'{name} has duplicate UID {uid}')
        rows[uid] = row
    return {'label': label, 'sha256': checksum, 'count': len(rows)}, rows


def _version_gap(row, name, uid):
    value = (row.get(GAP_COLUMN) or '').strip()
    if not re.fullmatch(r'\d+', value):
        raise ValueError(f'{name} has an invalid version gap for {uid}')
    return int(value)


def compare_history(inputs):
    """Return aggregate metadata and findings only for the current-batch overlap."""
    if not isinstance(inputs, dict) or not {CURRENT, DIFFERENCES} <= inputs.keys():
        raise ValueError('Current and historical difference CSV inputs are required')
    if not inputs.keys() <= set(HISTORY_KEYS):
        raise ValueError('Unknown history CSV input')
    metadata, rows = {}, {}
    required = {
        CURRENT: (UID_COLUMN,),
        DIFFERENCES: (UID_COLUMN, GAP_COLUMN),
        RISK: (UID_COLUMN, GAP_COLUMN, RISK_COLUMN),
    }
    for key in HISTORY_KEYS:
        if key in inputs:
            metadata[key], rows[key] = _read_register(inputs[key], key, required[key])
    for key in (DIFFERENCES, RISK):
        for uid, row in rows.get(key, {}).items():
            _version_gap(row, key, uid)
    if RISK in rows and not rows[RISK].keys() <= rows[DIFFERENCES].keys():
        raise ValueError('Risk register UID is outside the historical difference register')

    overlap = rows[CURRENT].keys() & rows[DIFFERENCES].keys()
    risk_overlap = rows[CURRENT].keys() & rows[RISK].keys() if RISK in rows else None
    gaps = Counter(str(_version_gap(rows[DIFFERENCES][uid], DIFFERENCES, uid)) for uid in overlap)
    risk_levels = Counter(
        (rows[RISK][uid].get(RISK_COLUMN) or '').strip() or '未记录'
        for uid in (risk_overlap or ())
    ) if risk_overlap is not None else None
    findings = []
    for uid in sorted(overlap):
        difference = rows[DIFFERENCES][uid]
        gap = _version_gap(difference, DIFFERENCES, uid)
        detail = (f"历史旧稿修订 {(difference.get('旧稿修订') or '').strip() or '未记录'}；"
                  f"12 月 8 日版本 {(difference.get('12月8日版本') or '').strip() or '未记录'}；"
                  f"相差 {gap} 版。仅表示本机历史副本差异，不代表数学错误。")
        findings.append(('history_overlap', '规范题', uid, 'history', '', 'problem', detail))
        if risk_overlap is not None and uid in risk_overlap:
            level = (rows[RISK][uid].get(RISK_COLUMN) or '').strip() or '未记录'
            findings.append(('history_risk_overlap', '规范题', uid, 'history', '', 'problem',
                             f'本批题同时命中首批风险表；级别 {level}，仍需专家裁决。'))
    summary = {
        CURRENT: metadata[CURRENT],
        DIFFERENCES: metadata[DIFFERENCES],
        RISK: metadata.get(RISK),
        'overlap_count': len(overlap),
        'risk_overlap_count': len(risk_overlap) if risk_overlap is not None else None,
        'overlap_version_gaps': dict(sorted(gaps.items(), key=lambda item: int(item[0]))),
        'overlap_risk_levels': dict(sorted(risk_levels.items())) if risk_levels is not None else None,
    }
    return summary, findings
