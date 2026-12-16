#!/usr/bin/env python3
"""The one place that asks the agent runtime about its background sessions. Claude Code answers from `claude agents --json`;
the Pi runtime has no list yet, so asking it says so.

  sessions(runtime)        (rows, why): rows is [{'id', 'session', 'name', 'state'}] or None when the list cannot be read,
                           and why says so; a caller that gets None changes nothing
  find(rows, ident)        the one row a recorded id names: its full id, its short id, or a prefix of 8 or more hex characters
  hits(rows, ident)        every row it names, for a caller that tells none from several
  log(ident, runtime)      (text, why): the session's recent output
  stop(ident, runtime)     (True, '') or (False, why)

A session's state is the runtime's own word: busy, idle, waiting, blocked, done or stopped.
"""
import json
import re
import subprocess
from untrusted import shown

LIVE = ('busy', 'idle', 'waiting', 'blocked')
ENDED = ('done', 'stopped', 'exited', 'failed', 'errored', 'killed')
PREFIX = re.compile(r'[0-9a-f]{8,}')
NOT_YET = 'the pi runtime has no list of background sessions yet: not supported'


def of(cfg):
    """The runtime a team's `run:` settings name, claude when they name none."""
    return str((cfg or {}).get('runtime') or 'claude')


def call(*args):
    try:
        r = subprocess.run(['claude', *args], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return None, f'claude {args[0]} did not run: {shown(e, 120)}'
    if r.returncode:
        return None, f'claude {args[0]} failed: {shown(r.stderr or r.stdout, 120)}'
    return r.stdout, ''


def rows_of(text):
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, list):
        return None
    rows = []
    for d in data:
        if not isinstance(d, dict) or not isinstance(d.get('state'), str) or not (d.get('sessionId') or d.get('id')):
            return None
        rows.append({'id': str(d.get('id') or ''), 'session': str(d.get('sessionId') or d.get('id')),
                     'name': str(d.get('name') or ''), 'state': d['state']})
    return rows


def sessions(runtime='claude'):
    if runtime == 'pi':
        return None, NOT_YET
    if runtime != 'claude':
        return None, f'the runtime {shown(runtime, 40)!r} has no list of background sessions'
    out, why = call('agents', '--json', '--all')
    if out is None:
        return None, why
    rows = rows_of(out)
    return (rows, '') if rows is not None else (None, 'the list of background sessions is not the JSON list expected')


def hits(rows, ident):
    """Every row `ident` names: none, one, or several for a prefix that two sessions share."""
    ident = str(ident or '')
    found = [r for r in rows or [] if ident and ident in (r['session'], r['id'])]
    if not found and PREFIX.fullmatch(ident):
        found = [r for r in rows or [] if r['session'].startswith(ident) or (r['id'] and r['id'].startswith(ident))]
    return found


def find(rows, ident):
    """The one row `ident` names, or None when none or several do."""
    found = hits(rows, ident)
    return found[0] if len(found) == 1 else None


def log(ident, runtime='claude'):
    if runtime != 'claude':
        return None, NOT_YET if runtime == 'pi' else f'the runtime {shown(runtime, 40)!r} has no session log'
    out, why = call('logs', str(ident))
    return out, why


def stop(ident, runtime='claude'):
    if runtime != 'claude':
        return False, NOT_YET if runtime == 'pi' else f'the runtime {shown(runtime, 40)!r} cannot stop a session'
    out, why = call('stop', str(ident))
    return out is not None, why
