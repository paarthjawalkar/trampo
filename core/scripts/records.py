#!/usr/bin/env python3
"""The records a person reads in the repository: markdown an agent writes from its own state and never reads back as it.
They sit under sessions/agents/<name>/, where no worker's sandbox may write.

An agent's wait on a person is a row in its blockers.md, keyed by what is missing, and a `block` line in its ledger written
in the same step; the row is marked cleared, with a `clear` line, when the wait ends. The rows are written from the agent's
own JSON (`blockers`), in the register format of run.py.
"""
from pathlib import Path

import run
from untrusted import shown

FILE_CAP = 200
HEAD = '| id | missing | items | owner | resume | status |\n| --- | --- | --- | --- | --- | --- |\n'


def folder(ws, name):
    return Path(ws) / 'sessions' / 'agents' / name


def table(head, rows):
    cells = [h.strip() for h in head.strip('|\n ').split('|')]
    return f"| {' | '.join(cells)} |\n| {' | '.join('---' for _ in cells)} |\n" + ''.join(
        f"| {' | '.join(run.cell(shown(c, 120)) for c in r)} |\n" for r in rows[:FILE_CAP])


def write(ws, name, files):
    """The paths of the files whose text is not already what is written: a file already as it should be is not touched, so a
    tick that changes nothing leaves the repository as it was."""
    out = []
    for leaf, text in files.items():
        f = folder(ws, name) / leaf
        if f.is_file() and f.read_text(encoding='utf-8') == text:
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding='utf-8')
        out.append(f)
    return out


def blockers(held, name):
    """blockers.md from the rows kept in the agent's state: each keyed by what is missing, open ones first."""
    rows = sorted(held.values(), key=lambda b: (bool(b['cleared']), b['id']))
    return (f'# Blockers: {name}\n\nOne row per missing thing, never per finding.\n\n' + HEAD + ''.join(
        '| ' + ' | '.join(str(b[k]) for k in ('id', 'missing', 'items', 'owner', 'resume')) + ' | '
        + (f"cleared {b['cleared']}" if b['cleared'] else f"open {b['opened']}{' cause=' + b['cause'] if b.get('cause') else ''} ask={b['ask']}")
        + ' |\n' for b in rows))


def block(held, key, ask, now_day, log, cause=None, **cells):
    """Add the open row `key` unless one is open, and write its `block` line in the same step."""
    if key in held and not held[key]['cleared']:
        return False
    row = {k: run.cell(cells[k]) for k in run.CELLS}
    if len(' | '.join(row.values())) > run.REG_CAP:
        row['missing'] = row['missing'][:run.REG_CAP // 2]
    held[key] = {'id': max([b['id'] for b in held.values()] or [0]) + 1, **row, 'ask': ask, 'opened': now_day, 'cleared': '',
                 **({'cause': cause} if cause else {})}
    log('block', cause=cause or 'approval-gate', ask=ask, note=key)
    return True


def clear(held, key, now_day, log):
    """Mark the open row `key` cleared and write its `clear` line in the same step."""
    if key not in held or held[key]['cleared']:
        return False
    held[key]['cleared'] = now_day
    log('clear', note=key)
    return True
