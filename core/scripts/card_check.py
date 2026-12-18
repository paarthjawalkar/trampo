#!/usr/bin/env python3
"""The card check: reads a card's record, `sessions/<card>/session.md`, and returns PASS or at most three gaps, ranked by
how surely each would stop the build. It reads the tables and one field only, never the prose, and text in a cell is shown
as data. Exit 0 on PASS, 1 on gaps, 2 on a record it cannot read."""
import argparse
import json
import re
import sys
from pathlib import Path

import common
from untrusted import shown

MAX_GAPS = 3
MIN_CRITERIA, MAX_CRITERIA, MAX_SIZE = 3, 5, 200
SURFACES = ('gate', 'approval', 'sandbox', 'path-check', 'untrusted-input')
CARD = re.compile(r'[\w#][\w.#:-]*')
CELL = re.compile(r'(?<!\\)\|')
PLACEHOLDER = re.compile(r'<.*>')
RANK = ('no-slice', 'no-test', 'misuse', 'oversize', 'criteria-count', 'no-size', 'touches-unknown')
WHO = {'no-slice': 'implementer', 'no-test': 'implementer', 'misuse': 'card author', 'oversize': 'approver',
       'criteria-count': 'implementer', 'no-size': 'implementer', 'touches-unknown': 'implementer'}


class Unreadable(Exception):
    pass


class Result:
    def __init__(self, code, gaps=(), reason=''):
        self.code, self.gaps, self.reason = code, list(gaps), reason

    def lines(self):
        if self.code == 0:
            return ['PASS']
        if self.code == 2:
            return [f'UNREADABLE: {self.reason}']
        return [f'GAPS ({len(self.gaps)}):'] + [f'{n}. {g["anchor"]} | answers: {g["who"]} | {g["question"]}'
                                                 for n, g in enumerate(self.gaps, 1)]

    def data(self):
        out = {'verdict': ('PASS', 'GAPS', 'UNREADABLE')[self.code], 'gaps': self.gaps}
        return {**out, 'reason': self.reason} if self.code == 2 else out


def cell(text):
    text = text.strip()
    return '' if PLACEHOLDER.fullmatch(text) else text


def sections(text):
    """{heading in lower case: its table rows as lists of cells, header first, separator dropped}, and the rows before the
    first heading under ''. Fenced code is skipped."""
    out, name, fenced = {'': []}, '', False
    for line in text.splitlines():
        if line.lstrip().startswith('```'):
            fenced = not fenced
        elif fenced:
            continue
        elif line.startswith('## '):
            name = line[3:].strip().lower()
            out.setdefault(name, [])
        elif line.startswith('|'):
            cells = [c.strip() for c in CELL.split(line.strip().strip('|'))] if line.rstrip().endswith('|') else \
                [c.strip() for c in CELL.split(line.strip()[1:])]
            if not all(re.fullmatch(r':?-{2,}:?', c) for c in cells):
                out[name].append(cells)
    return out


def table(rows, heading, columns):
    """[{column: cell}] of the first table under the heading, or raises Unreadable when it lacks a heading or a column."""
    if rows is None:
        raise Unreadable(f'no "## {heading}" heading')
    if not rows:
        raise Unreadable(f'the {heading} heading has no table')
    head = [c.lower() for c in rows[0]]
    missing = [c for c in columns if c.lower() not in head]
    if missing:
        raise Unreadable(f'the {heading} table has no {", ".join(missing)} column')
    return [{c: cell(r[head.index(c.lower())]) if head.index(c.lower()) < len(r) else '' for c in columns} for r in rows[1:]]


def find(secs, start):
    return next((v for k, v in secs.items() if k.startswith(start)), None)


def touches(secs):
    """True, False, or None when the Touches field is absent or reads as nothing known."""
    for row in secs[''][1:]:
        if row and row[0].lower() == 'touches':
            words = re.split(r'[\s,;]+', ' '.join(row[1:]).strip().lower())
            words = [w for w in words if w]
            if words and all(w in SURFACES or w == 'none' for w in words):
                return any(w in SURFACES for w in words)
            return None
    return None


def gaps_of(text):
    secs = sections(text)
    if find(secs, 'goal list') is None:
        raise Unreadable('no "## Goal list" heading')
    goal = table(find(secs, 'goal list'), 'Goal list', ['Slice', 'Requirement', 'Criteria', 'Expected size'])
    goal = [r for r in goal if any(r.values())]
    tests = find(secs, 'requirement-to-test map')
    tests = table(tests, 'Requirement-to-test map', ['Requirement', 'Test']) if tests else []
    found = []

    def gap(kind, anchor, question):
        found.append({'kind': kind, 'anchor': anchor, 'who': WHO[kind], 'question': question})

    if not goal:
        gap('no-slice', 'Goal list', 'Which vertical slices does the card cut into? The goal list has none.')
    wanted = []
    for n, row in enumerate(goal, 1):
        name, where = shown(row['Slice'], 80), f'Goal list, row {n}'
        count = len([c for c in row['Criteria'].split(';') if c.strip()])
        if not MIN_CRITERIA <= count <= MAX_CRITERIA:
            gap('criteria-count', where, f'Slice "{name}" lists {count} criteria: which {MIN_CRITERIA} to {MAX_CRITERIA} criteria '
                                         'define it, separated by semicolons?')
        size = re.search(r'\d+', row['Expected size'])
        if not size:
            gap('no-size', where, f'What is the expected size of slice "{name}" in changed lines outside tests?')
        elif int(size.group()) > MAX_SIZE:
            gap('oversize', where, f'Slice "{name}" is expected at {size.group()} changed lines outside tests, over {MAX_SIZE}: '
                                   'how is it split before slice one?')
        wanted += [r.strip() for r in row['Requirement'].split(';') if r.strip()]
    wanted += [r['Requirement'] for r in tests if r['Requirement']]
    proved = {re.sub(r'\s+', ' ', r['Requirement'].lower()) for r in tests if r['Test']}
    for req in dict.fromkeys(wanted):
        if re.sub(r'\s+', ' ', req.lower()) not in proved:
            gap('no-test', f'Requirement-to-test map, requirement {shown(req, 40)}', f'Which test proves requirement "{shown(req, 80)}"?')
    needs = touches(secs)
    if needs is None:
        gap('touches-unknown', 'Field table, row Touches', 'Does the item touch a gate, approval, sandbox, path check or untrusted '
            f'input? Set the Touches field to none, or to those it touches ({", ".join(SURFACES)}).')
    elif needs:
        misuse = find(secs, 'misuse table')
        rows = table(misuse, 'Misuse table', ['Who', 'Input they control', 'What the code must refuse', 'Test']) if misuse else []
        if not rows:
            gap('misuse', 'Misuse table', 'List who could misuse the rule, the input they control and what the code must refuse, '
                                          'one row each with its test.')
        for n, row in enumerate(rows, 1):
            if not all(row.values()):
                gap('misuse', f'Misuse table, row {n}', f'Row {n} lacks its who, its input, what the code must refuse or its test: '
                                                       'which are they?')
    found.sort(key=lambda g: RANK.index(g['kind']))
    return found[:MAX_GAPS]


def check(ws, card):
    """The card check of `sessions/<card>/session.md`. Never raises."""
    rel = f'sessions/{card}/session.md'
    try:
        if not CARD.fullmatch(str(card)):
            raise Unreadable(f'{shown(card, 40)!r} is not a card id')
        problem = common.path_problem(ws, rel)
        if problem:
            raise Unreadable(problem)
        f = Path(ws) / rel
        if not f.is_file():
            raise Unreadable(f'{rel} does not exist')
        try:
            text = f.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError) as e:
            raise Unreadable(f'{rel} cannot be read as text ({type(e).__name__})')
        try:
            gaps = gaps_of(text)
        except Unreadable as e:
            raise Unreadable(f'{rel}: {e}')
        return Result(1 if gaps else 0, gaps)
    except Unreadable as e:
        return Result(2, reason=str(e))


def refusal(ws, card):
    """Why the card check is not PASS, in one line naming each gap, or None when it passes."""
    r = check(ws, card)
    if r.code == 0:
        return None
    if r.code == 2:
        return f'The card check could not read the record: {r.reason}. A card check that cannot read is not a pass.'
    return 'The card check is not PASS: ' + '; '.join(f'{g["anchor"]} ({g["who"]}): {g["question"]}' for g in r.gaps)


def main(argv=None):
    p = argparse.ArgumentParser(prog='card_check.py', description='PASS, or at most three gaps, for a card record.')
    p.add_argument('card')
    p.add_argument('--ws', default='.')
    p.add_argument('--json', action='store_true')
    args = p.parse_args(argv)
    r = check(args.ws, args.card)
    print(json.dumps(r.data(), indent=1) if args.json else '\n'.join(r.lines()))
    return r.code


if __name__ == '__main__':
    sys.exit(main())
