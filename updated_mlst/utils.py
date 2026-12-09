# SPDX-License-Identifier: GPL-3.0-or-later
"""Small file and table helpers used by the command line tools."""

import gzip
import json
import os
import re
import shutil
from pathlib import Path


def ensure_dir(path):
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def open_text(path, mode='rt'):
    path = str(path)
    if path.endswith('.gz'):
        return gzip.open(path, mode, encoding=None if 'b' in mode else 'utf-8')
    return open(path, mode, encoding=None if 'b' in mode else 'utf-8')


def read_table(path, delimiter=None):
    """Read a TSV/CSV file with a header line. Blank and # lines are skipped."""
    with open_text(path) as fin:
        first = fin.readline()
        if not first:
            return [], []
        if delimiter is None:
            delimiter = '\t' if '\t' in first else ','
        header = first.rstrip('\n').split(delimiter)
        rows = []
        for line in fin:
            line = line.rstrip('\n')
            if not line or line.startswith('#'):
                continue
            parts = line.split(delimiter)
            if len(parts) < len(header):
                parts += [''] * (len(header) - len(parts))
            rows.append(dict(zip(header, parts)))
    return header, rows


def write_table(path, header, rows):
    with open_text(path, 'wt') as fout:
        fout.write('\t'.join(header) + '\n')
        for row in rows:
            if isinstance(row, dict):
                fout.write('\t'.join(str(row.get(h, '')) for h in header) + '\n')
            else:
                fout.write('\t'.join(str(x) for x in row) + '\n')


def atomic_write(path, text):
    path = Path(path)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, path)


def load_json(path):
    with open_text(path) as fin:
        return json.load(fin)


def dump_json(path, data):
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2))


def human_size(n):
    n = float(n)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return '%.1f %s' % (n, unit)
        n /= 1024.0


def safe_name(text):
    text = re.sub(r'[^A-Za-z0-9_.-]+', '_', str(text))
    return text.strip('._') or 'sample'


def chunked(items, size):
    buf = []
    for item in items:
        buf.append(item)
        if len(buf) >= size:
            yield buf
            buf = []
    if buf:
        yield buf


def find_tool(name):
    return shutil.which(name)


def short_path(path, max_len=42):
    text = str(path)
    if len(text) <= max_len:
        return text
    return '...' + text[-(max_len - 3):]
