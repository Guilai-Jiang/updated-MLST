# SPDX-License-Identifier: GPL-3.0-or-later
"""Allele-profile QC metrics."""

from .utils import open_text


def read_profile(path):
    with open_text(path) as fin:
        header = fin.readline().rstrip('\n').split('\t')
        line = fin.readline().rstrip('\n').split('\t')
    if not line or line == ['']:
        raise ValueError('empty profile: %s' % path)
    if header and header[0].startswith('#'):
        header = header[1:]
    elif header and header[0].lower() in ('sample', 'query', 'query genome'):
        header = header[1:]
    if len(line) == len(header) + 1:
        sample = line[0]
        values = line[1:]
    else:
        sample = 'sample'
        values = line
    return sample, header, values


def _missing(value):
    return value in ('', '-', '0', 'NA', 'na')


def _partial(value):
    return value.startswith('-') and len(value) > 1


def profile_qc(values, scheme_size=None):
    total = len(values)
    missing = sum(1 for v in values if _missing(v))
    partial = sum(1 for v in values if _partial(v))
    complete = total - missing - partial
    called = total - missing
    return {
        'loci': total,
        'expected_loci': scheme_size or total,
        'called': called,
        'complete': complete,
        'partial': partial,
        'missing': missing,
        'call_rate': called / float(total) if total else 0.0,
        'complete_rate': complete / float(total) if total else 0.0,
    }


def qc_row(sample, values, scheme_size=None, distance='', hc6='', hc650=''):
    row = profile_qc(values, scheme_size)
    row['sample'] = sample
    row['distance'] = distance
    row['hc6'] = hc6
    row['hc650'] = hc650
    return row


def flag_qc(row, min_call_rate=0.90):
    flags = []
    if row['call_rate'] < min_call_rate:
        flags.append('low_call_rate')
    if row['missing'] > 0:
        flags.append('missing_loci')
    if row['partial'] > 0:
        flags.append('partial_loci')
    try:
        if float(row.get('distance') or 0) > 150:
            flags.append('large_distance')
    except ValueError:
        pass
    return flags


def summarize_qc(rows, min_call_rate=0.90):
    total = len(rows)
    if not total:
        return {'samples': 0, 'mean_call_rate': 0.0, 'flagged': 0}
    mean = sum(float(r['call_rate']) for r in rows) / total
    flagged = sum(1 for r in rows if flag_qc(r, min_call_rate))
    return {
        'samples': total,
        'mean_call_rate': mean,
        'flagged': flagged,
    }
