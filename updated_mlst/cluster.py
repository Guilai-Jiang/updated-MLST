# SPDX-License-Identifier: GPL-3.0-or-later
"""Allelic distance matrix and single-linkage clusters."""

from .qc import _missing


def allele_distance(a, b):
    common = 0
    diff = 0
    for x, y in zip(a, b):
        if _missing(x) or _missing(y):
            continue
        common += 1
        if x != y:
            diff += 1
    return diff, common


def distance_matrix(profiles):
    n = len(profiles)
    mat = [[0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d, _ = allele_distance(profiles[i], profiles[j])
            mat[i][j] = d
            mat[j][i] = d
    return mat


def nearest_neighbor(mat, names, index):
    best = None
    for j, value in enumerate(mat[index]):
        if j == index:
            continue
        if best is None or value < best[1]:
            best = (names[j], value)
    return best


def single_linkage(mat, names, threshold):
    parent = list(range(len(names)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if mat[i][j] <= threshold:
                union(i, j)
    groups = {}
    for i, name in enumerate(names):
        groups.setdefault(find(i), []).append(name)
    clusters = []
    for k, members in enumerate(sorted(groups.values(), key=lambda x: (-len(x), x)), 1):
        clusters.append({
            'cluster': 'C%03d' % k,
            'members': sorted(members),
            'size': len(members),
        })
    return clusters


def cluster_table(clusters):
    rows = []
    for cluster in clusters:
        rows.append({
            'cluster': cluster['cluster'],
            'size': cluster['size'],
            'members': ', '.join(cluster['members']),
        })
    return rows
