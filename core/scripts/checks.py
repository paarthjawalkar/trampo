#!/usr/bin/env python3
"""What an incident, a failed release watch or an escape must name when it closes: the one check that would catch it next
time, and the "Production watch" section of a system runbook that the local monitor and the alert actions read.

check: test <path> | runbook <runbook>#<section> | review-check <class> | alert <runbook>#<section> | none: <reason>

A runbook's "Production watch" section holds one `### <name>` entry per check, each with lines such as `run: <command>`,
`query:`, `threshold:`, `action:` and `security: yes`. An `alert` names a section that holds a query, a threshold and an
action. core/adapters/monitoring-local keeps its own copy of the entry reader, as an adapter is one file."""
import re
from pathlib import Path

FORMS = 'test <path>, runbook <runbook>#<section>, review-check <class>, alert <runbook>#<section>, or none: <reason>'
WATCH = 'production watch'
KEYS = ('run', 'query', 'threshold', 'action', 'security', 'timeout')
HEADING = re.compile(r'^(#{1,6})[ \t]+(.+?)[ \t#]*$', re.M)
PLACEHOLDER = re.compile(r'<[^<>\n]*>')
RECORDS = ('incidents', 'sessions')
SAFE = re.compile(r'[\w][\w.-]{0,79}')


def runbook_file(ws, name):
    """The runbook file a name points at, or None: a system or flow name, or a path under runbooks/."""
    name = str(name).strip()
    if name.endswith('.md') and name.startswith('runbooks/') and '..' not in name.split('/'):
        found = [Path(ws) / name]
    elif SAFE.fullmatch(name):
        found = [Path(ws) / 'runbooks' / kind / f'{name}.md' for kind in ('systems', 'flows')]
    else:
        return None
    return next((f for f in found if f.is_file() and not f.is_symlink()), None)


def section(text, title):
    """The body of the first section titled `title`, up to the next heading of its level or above, or None."""
    heads = list(HEADING.finditer(text))
    for i, h in enumerate(heads):
        if h.group(2).strip().casefold() == str(title).strip().casefold():
            end = next((n.start() for n in heads[i + 1:] if len(n.group(1)) <= len(h.group(1))), len(text))
            return text[h.end():end]
    return None


def fields(body):
    return {k: v.strip() for k, v in ((m.group(1).lower(), m.group(2)) for m in re.finditer(rf'(?mi)^[ \t]*({"|".join(KEYS)}):[ \t]*(.*)$', body))}


def entries(text):
    """{check name: its fields} of the "Production watch" section: one `###` entry for each check."""
    found = {}
    for title, entry in watch_parts(text):
        found.setdefault(title, entry)
    return found


def watch_parts(text):
    """[(title, fields)] of every `###` entry of the watch section, in order: a title written twice is listed twice."""
    parts = re.split(r'(?m)^###[ \t]+(.+?)[ \t#]*$', section(text, WATCH) or '')
    return [(parts[i].strip(), fields(parts[i + 1])) for i in range(1, len(parts) - 1, 2)]


def duplicates(text):
    """Titles that head more than one entry of the watch section: the first is the one that is used."""
    titles = [t.casefold() for t, _ in watch_parts(text)]
    return sorted({t for t in titles if titles.count(t) > 1})


def watch_entry(ws, system, *names):
    """(the entry, its runbook file, its heading) of the check a system's runbook lists under any of `names`, else (None, None, None)."""
    f = runbook_file(ws, system)
    if not f:
        return None, None, None
    found = entries(f.read_text(encoding='utf-8', errors='replace'))
    wanted = [str(n).casefold() for n in names if n]
    for title, entry in found.items():
        if title.casefold() in wanted:
            return entry, f, title
    return None, f, None


def problem(ws, value):
    """Why `value` names no check, or None when it does. A path or a section it names must exist; an alert's section must
    hold a query, a threshold and an action."""
    value = str(value or '').strip()
    if not value or PLACEHOLDER.search(value):
        return f'name the check that would catch this next time, as `check:` with one of {FORMS}'
    if value.startswith('none:'):
        return None if value[5:].strip() else 'none: needs its reason: say why no check can hold it'
    m = re.fullmatch(r'(test|runbook|review-check|alert)[ \t]+(\S.*)', value)
    if not m:
        return f'"{value[:60]}" is not a check: write one of {FORMS}'
    kind, ref = m.groups()
    if kind == 'review-check':
        return None if re.fullmatch(r'[\w. -]{1,80}', ref.strip()) else 'review-check names a class of finding, in words'
    if kind == 'test':
        path = Path(ws) / ref.strip()
        root = Path(ws).resolve()
        real = path.resolve()
        ok = '..' not in ref.split('/') and not ref.startswith('/') and path.is_file() and root in real.parents \
            and real.relative_to(root).parts[0].casefold() not in RECORDS
        return None if ok else f'test {ref[:80]} is not a test file in the workspace (a record under incidents/ or sessions/ is no test): write its path, or write the test first'
    name, _, title = ref.partition('#')
    f = runbook_file(ws, name)
    if not f:
        return f'{kind} {ref[:80]}: there is no runbook {name.strip()[:60]!r} under runbooks/systems or runbooks/flows'
    body = section(f.read_text(encoding='utf-8', errors='replace'), title)
    if body is None:
        return f'{kind} {ref[:80]}: the runbook has no section {title.strip()[:60]!r}'
    if kind == 'alert':
        lacks = [k for k in ('query', 'threshold', 'action') if not fields(body).get(k) or PLACEHOLDER.search(fields(body)[k])]
        if lacks:
            return f'alert {ref[:80]}: its section lacks {", ".join(lacks)}: an alert is drafted in the runbook with its query, threshold and action'
    return None


CHECK_LINE = re.compile(r'(?mi)^check:[ \t]*(.*)$')


def record_problem(ws, text, what):
    """Why a record's text (an incident README, a watch record) may not be closed, or None."""
    m = CHECK_LINE.search(text)
    why = problem(ws, m.group(1) if m else '')
    return f'{what} closes only when it names its check: {why}' if why else None


def incident_head(ws, subject):
    """The metadata block of incidents/<subject>/README.md, or None when that is no incident record."""
    f = Path(ws) / 'incidents' / str(subject) / 'README.md'
    if '/' in str(subject) or str(subject) in ('', '.', '..') or not f.is_file():
        return None
    text = f.read_text(encoding='utf-8', errors='replace')
    head = text.split('---')[1] if text.startswith('---') and text.count('---') > 1 else ''
    kind = re.search(r'(?m)^kind:[ \t]*(\S+)', head)
    return None if kind and kind.group(1) != 'incident' else head


def incident_problem(ws, subject):
    """Why the incident record incidents/<subject>/README.md may not close, or None; also None when it is no incident's record.
    A folder name nobody can check is no excuse: any folder with a README of kind incident is held to the rule."""
    head = incident_head(ws, subject)
    return None if head is None else record_problem(ws, head, f'incident {str(subject)[:60]}')


def closed_problem(ws, subject):
    """Why an incident record that says `status: closed` names no valid check, or None."""
    head = incident_head(ws, subject)
    if head is None or not re.search(r'(?m)^status:[ \t]*closed\b', head):
        return None
    return record_problem(ws, head, f'incident {str(subject)[:60]}')
