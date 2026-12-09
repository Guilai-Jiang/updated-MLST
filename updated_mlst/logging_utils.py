# SPDX-License-Identifier: GPL-3.0-or-later
"""Logging and simple progress reporting."""

import logging
import sys
import time


def get_logger(name='updated_mlst', logfile=None, verbose=False):
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False
    logger.handlers.clear()
    fmt = logging.Formatter('%(asctime)s  %(levelname)-7s %(message)s', '%H:%M:%S')
    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(fmt)
    logger.addHandler(stream)
    if logfile:
        handler = logging.FileHandler(logfile, encoding='utf-8')
        handler.setFormatter(logging.Formatter(
            '%(asctime)s  %(levelname)-7s %(message)s'))
        logger.addHandler(handler)
    return logger


def format_duration(seconds):
    seconds = int(max(0, seconds))
    if seconds < 60:
        return '%ds' % seconds
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return '%dm%02ds' % (minutes, seconds)
    hours, minutes = divmod(minutes, 60)
    return '%dh%02dm' % (hours, minutes)


class Progress:
    def __init__(self, total, label='samples'):
        self.total = total
        self.label = label
        self.done = 0
        self.failed = 0
        self.start = time.time()

    def update(self, ok=True):
        self.done += 1
        if not ok:
            self.failed += 1
        elapsed = time.time() - self.start
        rate = self.done / elapsed if elapsed > 0 else 0.0
        left = self.total - self.done
        eta = left / rate if rate > 0 else 0.0
        return '%-8s %d/%d  failed=%d  %.1f/s  ETA %s' % (
            self.label, self.done, self.total, self.failed, rate,
            format_duration(eta))

    def summary(self):
        elapsed = time.time() - self.start
        return 'finished %d/%d, failed %d, %s' % (
            self.done, self.total, self.failed, format_duration(elapsed))
