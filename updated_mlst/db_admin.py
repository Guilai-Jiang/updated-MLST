# SPDX-License-Identifier: GPL-3.0-or-later
"""Database inspection and manifest helpers."""

import hashlib
import os

from .utils import dump_json, human_size, load_json

REQUIRED = (
    'core_scheme.cgMLST',
    'MLSTdb0.1.fasta',
    'new_profile_md5.csv',
    'new_HierCC.HierCC',
)


def sha256(path, chunk=1024 * 1024):
    digest = hashlib.sha256()
    with open(path, 'rb') as fin:
        while True:
            block = fin.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def count_lines(path):
    total = 0
    with open(path, 'rb') as fin:
        for _ in fin:
            total += 1
    return total


def check_db(path):
    files = []
    ok = True
    for name in REQUIRED:
        filename = os.path.join(path, name)
        exists = os.path.isfile(filename)
        size = os.path.getsize(filename) if exists else 0
        files.append({
            'file': name,
            'exists': exists,
            'size': size,
            'size_human': human_size(size),
            'sha256': sha256(filename) if exists else '',
        })
        if not exists:
            ok = False
    scheme = 0
    profiles = 0
    if os.path.isfile(os.path.join(path, 'core_scheme.cgMLST')):
        scheme = count_lines(os.path.join(path, 'core_scheme.cgMLST'))
    if os.path.isfile(os.path.join(path, 'new_profile_md5.csv')):
        profiles = max(0, count_lines(os.path.join(path, 'new_profile_md5.csv')) - 1)
    return {
        'path': os.path.abspath(path),
        'ok': ok,
        'files': files,
        'scheme_loci': scheme,
        'reference_profiles': profiles,
    }


def write_manifest(info, out_path):
    manifest = dict(info)
    manifest['format'] = 'updated-mlst-db-manifest/1'
    dump_json(out_path, manifest)
    return out_path


def verify_manifest(info, manifest_path):
    expected = load_json(manifest_path)
    problems = []
    for item in expected.get('files', []):
        current = next((x for x in info['files'] if x['file'] == item['file']), None)
        if current is None or not current['exists']:
            problems.append('%s is missing' % item['file'])
        elif current['sha256'] != item.get('sha256'):
            problems.append('%s checksum differs' % item['file'])
    return problems


def db_text(info):
    lines = [
        'Database : %s' % info['path'],
        'Status   : %s' % ('OK' if info['ok'] else 'INCOMPLETE'),
        'Loci     : %d' % info['scheme_loci'],
        'Profiles : %d' % info['reference_profiles'],
        '',
    ]
    for item in info['files']:
        lines.append('%-24s %10s  %s' % (
            item['file'], item['size_human'], 'ok' if item['exists'] else 'missing'))
    return '\n'.join(lines) + '\n'
