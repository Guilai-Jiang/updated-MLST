# SPDX-License-Identifier: GPL-3.0-or-later
"""Downstream analyses on allele profiles."""

import os

from .cluster import (cluster_table, distance_matrix, nearest_neighbor,
                      single_linkage)
from .qc import read_profile
from .utils import write_table


def load_profiles(directory):
    names = []
    profiles = []
    header = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith('.alleles.profile'):
            continue
        sample, loci, values = read_profile(os.path.join(directory, name))
        names.append(sample)
        profiles.append(values)
        if not header:
            header = loci
    return names, header, profiles


def profile_matrix(names, header, profiles):
    rows = []
    for name, values in zip(names, profiles):
        row = {'sample': name}
        for locus, value in zip(header, values):
            row[locus] = value
        rows.append(row)
    return rows


def distance_summary(matrix, names):
    rows = []
    for i, name in enumerate(names):
        nearest = nearest_neighbor(matrix, names, i)
        others = [matrix[i][j] for j in range(len(names)) if j != i]
        rows.append({
            'sample': name,
            'nearest': nearest[0] if nearest else '',
            'nearest_distance': nearest[1] if nearest else '',
            'mean_distance': ('%.1f' % (sum(others) / len(others))) if others else '0.0',
        })
    return rows


def locus_quality(header, profiles):
    rows = []
    total = float(len(profiles)) or 1.0
    for index, locus in enumerate(header):
        values = [profile[index] for profile in profiles]
        missing = sum(1 for v in values if v in ('-', '', '0'))
        partial = sum(1 for v in values if v.startswith('-') and len(v) > 1)
        called = len(values) - missing
        rows.append({
            'locus': locus,
            'samples': len(values),
            'called': called,
            'missing': missing,
            'partial': partial,
            'call_rate': '%.3f' % (called / total),
        })
    return rows


def analyze_directory(directory, threshold=10):
    names, header, profiles = load_profiles(directory)
    if not names:
        return {'names': [], 'header': [], 'profiles': [], 'matrix': [],
                'distance': [], 'clusters': [], 'loci': [], 'matrix_rows': [],
                'threshold': threshold}
    matrix = distance_matrix(profiles)
    clusters = single_linkage(matrix, names, threshold)
    return {
        'names': names,
        'header': header,
        'profiles': profiles,
        'matrix': matrix,
        'distance': distance_summary(matrix, names),
        'clusters': clusters,
        'loci': locus_quality(header, profiles),
        'matrix_rows': profile_matrix(names, header, profiles),
        'threshold': threshold,
    }


def write_analysis(result, outdir):
    paths = {}
    if not result['names']:
        return paths
    matrix_path = os.path.join(outdir, 'profile_matrix.tsv')
    write_table(matrix_path, ['sample'] + result['header'], result['matrix_rows'])
    paths['matrix'] = matrix_path
    distance_path = os.path.join(outdir, 'distance.tsv')
    write_table(distance_path, ['sample', 'nearest', 'nearest_distance',
                                'mean_distance'], result['distance'])
    paths['distance'] = distance_path
    cluster_path = os.path.join(outdir, 'clusters.tsv')
    write_table(cluster_path, ['cluster', 'size', 'members'],
                cluster_table(result['clusters']))
    paths['clusters'] = cluster_path
    locus_path = os.path.join(outdir, 'locus_quality.tsv')
    write_table(locus_path, ['locus', 'samples', 'called', 'missing',
                             'partial', 'call_rate'], result['loci'])
    paths['loci'] = locus_path
    return paths


def analysis_text(result):
    lines = []
    lines.append('Samples  : %d' % len(result['names']))
    lines.append('Loci     : %d' % len(result['header']))
    if result['clusters']:
        lines.append('Clusters : %d at threshold %s' % (len(result['clusters']),
                                                        result.get('threshold', 10)))
    if result['distance']:
        lines.append('')
        lines.append('Nearest neighbour distances')
        for row in result['distance']:
            lines.append('  %-16s %-16s %s' % (
                row['sample'], row['nearest'], row['nearest_distance']))
    if result['loci']:
        low = sum(1 for row in result['loci'] if float(row['call_rate']) < 0.9)
        lines.append('')
        lines.append('Low-call loci: %d' % low)
    return '\n'.join(lines) + '\n'
