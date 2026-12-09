# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line interface for the updated MLST program."""

import os
from datetime import datetime

import click

from . import __version__, analysis, configure
from .analysis import analysis_text, analyze_directory, write_analysis
from .batch import BatchRunner
from .cluster import cluster_table
from .config import DEFAULTS, load_config, validate_config
from .configure import (check_tools, default_db_folder, missing_db_files,
                        set_db_folder)
from .db_admin import check_db, db_text
from .logging_utils import get_logger
from .qc import profile_qc, read_profile
from .read_seq import process_input_file
from .report import read_summary_dir, write_html, write_tsv
from .run_cgmlst import run_cgmlst
from .run_print import print_name
from .write_result import write_cgMLST, write_summary

SEPARATOR = '=' * 89


def _resolve_database(db):
    folder = db or default_db_folder()
    if folder is None:
        raise click.ClickException(
            'updated MLST database not found. Pass --db PATH or set UPDATED_MLST_DB.')
    try:
        set_db_folder(folder)
    except ValueError as exc:
        raise click.ClickException(str(exc))
    missing = missing_db_files(folder)
    if missing:
        raise click.ClickException(
            'Database directory {0} is missing: {1}'.format(folder, ', '.join(missing)))


def _apply_config(config_path, n_thread, min_call_rate):
    cfg = dict(DEFAULTS)
    if config_path:
        cfg.update(load_config(config_path))
    if n_thread is not None:
        cfg['threads'] = int(n_thread)
    if min_call_rate is not None:
        cfg['min_call_rate'] = float(min_call_rate)
    errors = validate_config(cfg)
    if errors:
        raise click.ClickException('; '.join(errors))
    configure.scheme_info.update({
        'min_iden': float(cfg['min_iden']),
        'min_frag': float(cfg['min_frag']),
        'max_iden': float(cfg['max_iden']),
    })
    return cfg


@click.command()
@click.option('-q', '--query', default=None,
              help='Input genome file (fasta/fastq, optionally gzipped).')
@click.option('-p', '--prefix', default=None, help='Prefix for output files.')
@click.option('-o', '--outdir', default=None, help='Output directory for results.')
@click.option('-n', '--n_thread', default=None, type=int,
              help='Number of threads to use (default 8).')
@click.option('--db', default=None,
              help='Database directory. Defaults to $UPDATED_MLST_DB, the conda '
                   'share directory, or ./db next to the source checkout.')
@click.option('--gui', is_flag=True, help='Launch the desktop interface.')
@click.option('--batch', 'batch_sheet', default=None,
              help='Run a batch from a TSV/CSV sample sheet.')
@click.option('--workers', default=2, type=int,
              help='Number of samples processed in parallel in batch mode.')
@click.option('--resume/--no-resume', default=True,
              help='Skip samples that already have a finished summary.')
@click.option('--validate-db', is_flag=True, help='Check database files and exit.')
@click.option('--report', 'report_dir', default=None,
              help='Build a TSV/HTML report from an output directory.')
@click.option('--html', 'html_out', default=None,
              help='Write an HTML report after a single-sample run.')
@click.option('--tsv', 'tsv_out', default=None,
              help='Write a summary table after a single-sample run.')
@click.option('--config', 'config_path', default=None,
              help='Load defaults from a JSON or key=value config file.')
@click.option('--log', 'log_path', default=None, help='Write a run log to this file.')
@click.option('--min-call-rate', default=None, type=float,
              help='Warn when the allele call rate is below this value.')
@click.option('--cluster-threshold', default=10, type=int,
              help='Allelic distance threshold for single-linkage clusters.')
@click.option('--dry-run', is_flag=True, help='Print the resolved command and exit.')
@click.option('--verbose', is_flag=True, help='Print debug messages.')
@click.version_option(__version__, prog_name='updated-mlst')
def main(query, prefix, outdir, n_thread, db, gui, batch_sheet, workers, resume,
         validate_db, report_dir, html_out, tsv_out, config_path, log_path,
         min_call_rate, cluster_threshold, dry_run, verbose):
    if gui:
        from .gui import main as gui_main
        gui_main()
        return

    cfg = _apply_config(config_path, n_thread, min_call_rate)
    logger = get_logger('updated_mlst', log_path, verbose)

    if validate_db:
        folder = db or default_db_folder()
        if not folder:
            raise click.ClickException('no database directory given')
        info = check_db(folder)
        click.echo(db_text(info))
        if not info['ok']:
            raise click.ClickException('database is incomplete')
        return

    if report_dir:
        rows = read_summary_dir(report_dir)
        if not rows:
            raise click.ClickException('no *.summary.txt found in %s' % report_dir)
        result = analyze_directory(report_dir, cluster_threshold)
        write_analysis(result, report_dir)
        tsv = tsv_out or os.path.join(report_dir, 'report.tsv')
        html = html_out or os.path.join(report_dir, 'report.html')
        low_loci = [r for r in result['loci'] if float(r['call_rate']) < 0.9][:30]
        write_tsv(rows, tsv)
        write_html(rows, html, title='updated MLST 分析报告',
                   clusters=cluster_table(result['clusters']),
                   distance_rows=result['distance'], locus_rows=low_loci)
        click.echo(analysis_text(result))
        click.echo('TSV report : %s' % tsv)
        click.echo('HTML report: %s' % html)
        return

    if batch_sheet:
        folder = db or default_db_folder()
        if not folder:
            raise click.ClickException('no database directory given')
        runner = BatchRunner(batch_sheet, outdir or 'batch_out', db=folder,
                             threads=cfg['threads'], workers=workers,
                             resume=resume, logger=logger)
        result = runner.run()
        rows = runner.collect()
        analysis_result = analyze_directory(runner.outdir, cluster_threshold)
        write_analysis(analysis_result, runner.outdir)
        click.echo('Batch finished: %d ok, %d failed, %d total'
                   % (result['ok'], result['failed'], result['total']))
        click.echo(analysis_text(analysis_result))
        click.echo('Summary: %s' % os.path.join(runner.outdir, 'batch_summary.tsv'))
        if html_out:
            low_loci = [r for r in analysis_result['loci']
                        if float(r['call_rate']) < 0.9][:30]
            write_html(rows, html_out, title='updated MLST batch report',
                       clusters=cluster_table(analysis_result['clusters']),
                       distance_rows=analysis_result['distance'],
                       locus_rows=low_loci)
        return

    if not (query and prefix and outdir):
        raise click.UsageError('-q/--query, -p/--prefix and -o/--outdir are required')

    if dry_run:
        click.echo('updated-mlst -q %s -p %s -o %s -n %s'
                   % (query, prefix, outdir, cfg['threads']))
        return

    print_name()
    try:
        check_tools()
    except RuntimeError as exc:
        raise click.ClickException(str(exc))
    _resolve_database(db)

    print('Database directory : {0}'.format(configure.db_folder))
    outdir_abpath = os.path.abspath(outdir)
    if not os.path.exists(outdir_abpath):
        os.makedirs(outdir_abpath, exist_ok=True)
        print('The working directory does not exist. Created directory: {0}'.format(outdir_abpath))
    else:
        print('The working directory already exists: {0}'.format(outdir_abpath))

    fasta = process_input_file(query, outdir_abpath)
    print(SEPARATOR)
    try:
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print('\033[33m{0} Running cgMLST typing and hierarchical clustering\033[0m'.format(current_time))
        logger.info('start %s', prefix)
        show_data, alleles, hiercc = run_cgmlst(fasta, cfg['threads'])
        write_cgMLST(outdir_abpath, prefix, alleles)
        summary_row = [prefix,
                       hiercc['Reference_genome'],
                       hiercc['Allelic_distance'],
                       hiercc['Hierarchical_cluster_level - HC6'],
                       hiercc['Hierarchical_cluster_level - HC650']]
        write_summary(outdir_abpath, prefix, summary_row)
        print('\n'.join(show_data))
        print(SEPARATOR)

        profile_path = os.path.join(outdir_abpath, prefix + '.alleles.profile')
        qc = None
        if os.path.isfile(profile_path):
            sample, header, values = read_profile(profile_path)
            qc = profile_qc(values, len(header))
            qc['sample'] = sample
            qc['distance'] = hiercc['Allelic_distance']
            print('Loci called : {0}/{1}'.format(qc['called'], qc['loci']))
            print('Call rate   : {0:.3f}'.format(qc['call_rate']))
            if qc['call_rate'] < cfg['min_call_rate']:
                print('\033[31mWarning: call rate below {0:.2f}\033[0m'.format(
                    cfg['min_call_rate']))
            simple = analyze_directory(outdir_abpath, cluster_threshold)
            low = sum(1 for row in simple['loci'] if float(row['call_rate']) < 0.9)
            print('Low-call loci: {0}'.format(low))
        if tsv_out:
            write_tsv([{'sample': prefix,
                        'Query genome': prefix,
                        'Reference genome': hiercc['Reference_genome'],
                        'Allelic distance': hiercc['Allelic_distance'],
                        'HC6': hiercc['Hierarchical_cluster_level - HC6'],
                        'HC650': hiercc['Hierarchical_cluster_level - HC650']}],
                      tsv_out)
        if html_out:
            row = {'sample': prefix, 'Query genome': prefix,
                   'Reference genome': hiercc['Reference_genome'],
                   'Allelic distance': hiercc['Allelic_distance'],
                   'HC6': hiercc['Hierarchical_cluster_level - HC6'],
                   'HC650': hiercc['Hierarchical_cluster_level - HC650']}
            write_html([row], html_out, title='updated MLST 分析报告',
                       qc_rows=[qc] if qc else None)
        logger.info('done %s distance=%s', prefix, hiercc['Allelic_distance'])
    finally:
        if os.path.exists(fasta):
            os.remove(fasta)


if __name__ == '__main__':
    main()
