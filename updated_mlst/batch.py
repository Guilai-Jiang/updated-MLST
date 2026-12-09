# SPDX-License-Identifier: GPL-3.0-or-later
"""Batch runner built on the single-sample command line."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from .logging_utils import Progress, get_logger
from .utils import ensure_dir, read_table, write_table
from .validate import validate_sample_sheet


class BatchRunner:
    def __init__(self, sheet, outdir, db=None, threads=1, workers=2,
                 resume=True, extra_args=None, logger=None):
        self.sheet = sheet
        self.outdir = os.path.abspath(outdir)
        self.db = db
        self.threads = int(threads)
        self.workers = max(1, int(workers))
        self.resume = bool(resume)
        self.extra_args = list(extra_args or [])
        self.logger = logger or get_logger('updated_mlst.batch')

    def load_rows(self):
        _, rows = read_table(self.sheet)
        checked = validate_sample_sheet(rows, base_dir=os.path.dirname(self.sheet))
        if not checked:
            raise ValueError('sample sheet is empty: %s' % self.sheet)
        return checked

    def command_for(self, sample, genome):
        sample_dir = os.path.join(self.outdir, sample)
        cmd = [sys.executable, '-m', 'updated_mlst',
               '-q', genome, '-p', sample, '-o', sample_dir,
               '-n', str(self.threads)]
        if self.db:
            cmd += ['--db', self.db]
        cmd += self.extra_args
        return cmd

    def _run_one(self, row):
        sample = row['sample']
        sample_dir = ensure_dir(os.path.join(self.outdir, sample))
        done_flag = os.path.join(sample_dir, '.done')
        fail_flag = os.path.join(sample_dir, '.failed')
        summary = os.path.join(sample_dir, sample + '.summary.txt')
        if self.resume and os.path.isfile(done_flag) and os.path.isfile(summary):
            return sample, True, 'skipped'
        if not row['ok']:
            with open(fail_flag, 'w', encoding='utf-8') as fout:
                fout.write(row['message'] + '\n')
            return sample, False, row['message']
        log_path = os.path.join(sample_dir, sample + '.run.log')
        try:
            with open(log_path, 'w', encoding='utf-8') as log:
                proc = subprocess.run(self.command_for(sample, row['genome']),
                                      stdout=log, stderr=subprocess.STDOUT)
            if proc.returncode == 0 and os.path.isfile(summary):
                open(done_flag, 'w').close()
                if os.path.exists(fail_flag):
                    os.remove(fail_flag)
                return sample, True, 'ok'
            with open(fail_flag, 'w', encoding='utf-8') as fout:
                fout.write('exit code %d\n' % proc.returncode)
            return sample, False, 'exit code %d' % proc.returncode
        except Exception as exc:
            with open(fail_flag, 'w', encoding='utf-8') as fout:
                fout.write(str(exc) + '\n')
            return sample, False, str(exc)

    def run(self):
        rows = self.load_rows()
        ensure_dir(self.outdir)
        progress = Progress(len(rows), 'batch')
        ok = 0
        failed = 0
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = [pool.submit(self._run_one, row) for row in rows]
            for future in as_completed(futures):
                sample, good, message = future.result()
                if good:
                    ok += 1
                else:
                    failed += 1
                self.logger.info(progress.update(good))
                if not good:
                    self.logger.warning('%s: %s', sample, message)
        self.logger.info(progress.summary())
        return {'total': len(rows), 'ok': ok, 'failed': failed}

    def collect(self):
        rows = []
        for name in sorted(os.listdir(self.outdir)):
            sample_dir = os.path.join(self.outdir, name)
            if not os.path.isdir(sample_dir):
                continue
            summary = os.path.join(sample_dir, name + '.summary.txt')
            if not os.path.isfile(summary):
                continue
            header, data = read_table(summary)
            for row in data:
                row['sample'] = name
                rows.append(row)
        if rows:
            header = ['sample', 'Query genome', 'Reference genome',
                      'Allelic distance', 'HC6', 'HC650']
            write_table(os.path.join(self.outdir, 'batch_summary.tsv'), header, rows)
        return rows
