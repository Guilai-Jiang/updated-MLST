# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the downstream analysis layer."""

import os

from updated_mlst import analysis


def _write_profile(path, sample, values):
    path.write_text('#Query\tl1\tl2\tl3\n%s\t%s\n' % (sample, '\t'.join(values)),
                    encoding='utf-8')


def test_analyze_directory(tmp_path):
    _write_profile(tmp_path / 'a.alleles.profile', 'A', ['x', 'y', 'z'])
    _write_profile(tmp_path / 'b.alleles.profile', 'B', ['x', 'y', 'w'])
    _write_profile(tmp_path / 'c.alleles.profile', 'C', ['-', 'y', 'z'])
    result = analysis.analyze_directory(tmp_path, threshold=1)
    assert result['names'] == ['A', 'B', 'C']
    assert len(result['header']) == 3
    assert result['distance'][0]['nearest'] in ('B', 'C')
    assert result['clusters']
    assert any(row['missing'] == 1 for row in result['loci'])


def test_write_analysis(tmp_path):
    _write_profile(tmp_path / 'a.alleles.profile', 'A', ['x', 'y', 'z'])
    _write_profile(tmp_path / 'b.alleles.profile', 'B', ['x', 'y', 'z'])
    result = analysis.analyze_directory(tmp_path, threshold=2)
    paths = analysis.write_analysis(result, tmp_path)
    assert os.path.isfile(paths['matrix'])
    assert os.path.isfile(paths['clusters'])
    assert 'A' in open(paths['clusters'], encoding='utf-8').read()
