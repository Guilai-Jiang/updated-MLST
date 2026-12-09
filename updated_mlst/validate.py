# SPDX-License-Identifier: GPL-3.0-or-later
"""Input genome checks and sample-sheet handling."""

import math
import os

from .utils import open_text


def iter_fasta(path):
    name = None
    parts = []
    with open_text(path) as fin:
        for line in fin:
            line = line.rstrip('\n')
            if not line:
                continue
            if line.startswith('>'):
                if name is not None:
                    yield name, ''.join(parts)
                name = line[1:].split()[0] if line[1:].strip() else 'contig'
                parts = []
            else:
                parts.append(line.strip())
    if name is not None:
        yield name, ''.join(parts)


def fasta_stats(path):
    lengths = []
    gc = 0
    ns = 0
    total = 0
    for _, seq in iter_fasta(path):
        n = len(seq)
        if n == 0:
            continue
        upper = seq.upper()
        lengths.append(n)
        total += n
        gc += upper.count('G') + upper.count('C')
        ns += upper.count('N')
    if not lengths:
        raise ValueError('no sequences found: %s' % path)
    lengths.sort(reverse=True)
    half = total / 2.0
    acc = 0
    n50 = 0
    for value in lengths:
        acc += value
        if acc >= half:
            n50 = value
            break
    n90 = 0
    acc = 0
    target = total * 0.9
    for value in lengths:
        acc += value
        if acc >= target:
            n90 = value
            break
    return {
        'contigs': len(lengths),
        'length': total,
        'max_contig': lengths[0],
        'n50': n50,
        'n90': n90,
        'gc': gc / float(total) if total else 0.0,
        'n_frac': ns / float(total) if total else 0.0,
    }


def validate_genome(path, min_length=100000, max_n_frac=0.05):
    stats = fasta_stats(path)
    warnings = []
    if stats['length'] < min_length:
        warnings.append('assembly is shorter than %d bp' % min_length)
    if stats['n_frac'] > max_n_frac:
        warnings.append('ambiguous bases above %.1f%%' % (max_n_frac * 100))
    if stats['contigs'] > 2000:
        warnings.append('more than 2000 contigs; check assembly quality')
    if stats['max_contig'] < 5000:
        warnings.append('largest contig is only %d bp' % stats['max_contig'])
    return {'path': str(path), 'stats': stats, 'warnings': warnings}


def validate_sample_sheet(rows, base_dir=None):
    checked = []
    for index, row in enumerate(rows, 1):
        sample = (row.get('sample') or row.get('Sample') or
                  row.get('name') or 'sample%d' % index).strip()
        genome = (row.get('genome') or row.get('fasta') or
                  row.get('path') or '').strip()
        if not genome:
            checked.append({'sample': sample, 'genome': '', 'ok': False,
                            'message': 'missing genome column'})
            continue
        if base_dir and not os.path.isabs(genome):
            genome = os.path.join(base_dir, genome)
        ok = os.path.isfile(genome)
        checked.append({
            'sample': sample,
            'genome': genome,
            'ok': ok,
            'message': '' if ok else 'file not found',
        })
    return checked
