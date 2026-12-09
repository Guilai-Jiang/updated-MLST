# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuration loading and validation."""

import json
from pathlib import Path

DEFAULTS = {
    'threads': 8,
    'min_iden': 0.65,
    'min_frag': 0.60,
    'max_iden': 0.95,
    'hc_levels': ['HC6', 'HC650'],
    'min_call_rate': 0.90,
    'report_formats': ['tsv'],
    'resume': True,
    'keep_temp': False,
    'log_level': 'INFO',
}

_SCALARS = {
    'int': int,
    'float': float,
    'bool': lambda x: str(x).lower() in ('1', 'true', 'yes', 'on'),
    'str': str,
}


def _parse_value(text):
    text = text.strip()
    if text.lower() in ('true', 'false', 'yes', 'no', 'on', 'off'):
        return text.lower() in ('true', 'yes', 'on')
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    if text.startswith('[') and text.endswith(']'):
        return [x.strip() for x in text[1:-1].split(',') if x.strip()]
    return text


def load_config(path):
    path = Path(path)
    if path.suffix.lower() == '.json':
        with open(path, encoding='utf-8') as fin:
            return json.load(fin)
    data = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '=' in line:
            key, value = line.split('=', 1)
        elif ':' in line:
            key, value = line.split(':', 1)
        else:
            continue
        data[key.strip()] = _parse_value(value)
    return data


def merge_config(base, override):
    result = dict(base)
    for key, value in override.items():
        if value is not None:
            result[key] = value
    return result


def validate_config(cfg):
    errors = []
    if not 0 < float(cfg.get('min_iden', 0)) < 1:
        errors.append('min_iden must be between 0 and 1')
    if not 0 < float(cfg.get('min_frag', 0)) <= 1:
        errors.append('min_frag must be between 0 and 1')
    if float(cfg.get('min_iden', 0)) >= float(cfg.get('max_iden', 1)):
        errors.append('min_iden must be smaller than max_iden')
    if not 0 <= float(cfg.get('min_call_rate', 0)) <= 1:
        errors.append('min_call_rate must be between 0 and 1')
    if int(cfg.get('threads', 0)) < 1:
        errors.append('threads must be >= 1')
    levels = cfg.get('hc_levels') or []
    if not levels:
        errors.append('hc_levels cannot be empty')
    return errors


def config_text(cfg):
    lines = []
    for key in sorted(cfg):
        value = cfg[key]
        if isinstance(value, list):
            value = '[' + ', '.join(str(x) for x in value) + ']'
        lines.append('%s = %s' % (key, value))
    return '\n'.join(lines) + '\n'
