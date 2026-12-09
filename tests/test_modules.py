# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the helper modules (no database or external tools needed)."""

import json

from updated_mlst import batch, cluster, config, db_admin, qc, report, utils, validate


def test_config_roundtrip(tmp_path):
    path = tmp_path / 'cfg.ini'
    path.write_text('threads = 4\nmin_iden = 0.7\nhc_levels = [HC6, HC650]\n',
                    encoding='utf-8')
    cfg = config.load_config(path)
    assert cfg['threads'] == 4
    assert cfg['min_iden'] == 0.7
    assert cfg['hc_levels'] == ['HC6', 'HC650']
    merged = config.merge_config(config.DEFAULTS, cfg)
    assert merged['threads'] == 4
    assert config.validate_config(merged) == []


def test_config_rejects_bad_values():
    cfg = dict(config.DEFAULTS)
    cfg['min_iden'] = 0.9
    cfg['max_iden'] = 0.8
    assert config.validate_config(cfg)


def test_fasta_stats(tmp_path):
    path = tmp_path / 'g.fna'
    path.write_text('>a\nACGTACGTNN\n>b\nGGCC\n', encoding='utf-8')
    stats = validate.fasta_stats(path)
    assert stats['contigs'] == 2
    assert stats['length'] == 14
    assert 0 < stats['gc'] < 1
    assert stats['n_frac'] > 0


def test_sample_sheet(tmp_path):
    genome = tmp_path / 'a.fna'
    genome.write_text('>a\nACGT\n', encoding='utf-8')
    sheet = tmp_path / 'samples.tsv'
    sheet.write_text('sample\tgenome\na\ta.fna\nb\tb.fna\n', encoding='utf-8')
    _, rows = utils.read_table(sheet)
    checked = validate.validate_sample_sheet(rows, base_dir=str(tmp_path))
    assert checked[0]['ok'] is True
    assert checked[1]['ok'] is False


def test_profile_qc():
    result = qc.profile_qc(['a', '-', '-b', 'c'])
    assert result['loci'] == 4
    assert result['called'] == 3
    assert result['missing'] == 1
    assert result['partial'] == 1
    assert result['complete'] == 2
    assert abs(result['call_rate'] - 0.75) < 1e-9


def test_allele_distance():
    diff, common = cluster.allele_distance(['a', 'b', '-'], ['a', 'c', 'c'])
    assert diff == 1
    assert common == 2


def test_single_linkage():
    mat = [[0, 1, 5], [1, 0, 5], [5, 5, 0]]
    groups = cluster.single_linkage(mat, ['a', 'b', 'c'], 2)
    assert [g['members'] for g in groups] == [['a', 'b'], ['c']]


def test_report_files(tmp_path):
    rows = [{'sample': 'a', 'Query genome': 'a', 'Reference genome': 'R',
             'Allelic distance': '5', 'HC6': '1', 'HC650': '2'}]
    tsv = report.write_tsv(rows, tmp_path / 'r.tsv')
    html = report.write_html(rows, tmp_path / 'r.html', title='test')
    assert 'Allelic distance' in open(tsv, encoding='utf-8').read()
    assert '<table>' in open(html, encoding='utf-8').read()


def test_db_check(tmp_path):
    (tmp_path / 'core_scheme.cgMLST').write_text('a\nb\nc\n', encoding='utf-8')
    (tmp_path / 'MLSTdb0.1.fasta').write_text('>x\nACGT\n', encoding='utf-8')
    (tmp_path / 'new_profile_md5.csv').write_text('h1\th2\na\tb\nc\td\n',
                                                  encoding='utf-8')
    (tmp_path / 'new_HierCC.HierCC').write_text('x\ty\n', encoding='utf-8')
    info = db_admin.check_db(tmp_path)
    assert info['ok'] is True
    assert info['scheme_loci'] == 3
    assert info['reference_profiles'] == 2


def test_batch_command(tmp_path):
    runner = batch.BatchRunner(tmp_path / 's.tsv', tmp_path / 'out',
                               db='db', threads=2)
    cmd = runner.command_for('s1', 'g.fna')
    assert cmd[:3] == [cmd[0], '-m', 'updated_mlst']
    assert '-q' in cmd and 's1' in cmd
