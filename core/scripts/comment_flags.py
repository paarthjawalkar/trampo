#!/usr/bin/env python3
"""The std-01 flags on the comments a diff adds, for a reviewer to confirm or dismiss.

  comment_flags.py DIFF

Prints one line per flag, each a MINOR finding of class std-01, and always exits 0: a flag never blocks. An added comment
is flagged when it runs over 2 lines (`long`), holds a number with a unit, s, ms, MiB, GiB or % (`unit`), or is a docstring
that names 3 or more constants its module defines in the diff (`constants`). Only Python, shell, TypeScript and JavaScript
are read, and only a comment that fills its line: a comment after code, a heredoc body and a quoted path are left out. A
diff it cannot read gives no flag. The diff is someone else's text: it is read, never run, and quoted only as data: a path
with any character beyond letters, digits and `./@+-_` is printed in quotes, as the comment always is.
"""
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

Flag = namedtuple('Flag', 'path line rule text')
LONG = 2
LANGUAGES = {'.py': 'python', '.sh': 'shell', '.bash': 'shell', '.ts': 'script', '.tsx': 'script', '.js': 'script',
             '.jsx': 'script', '.mjs': 'script', '.cjs': 'script'}
PLAIN_PATH = re.compile(r'[\w./@+-]+')
HUNK = re.compile(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@')
UNIT = re.compile(r'(?<![\w.])\d+(?:\.\d+)?\s?(?:ms|s|MiB|GiB|%)(?![\w%])')
TRIPLE = re.compile(r'^\s*[rRuU]?("""|\'\'\')')
HEREDOC = re.compile(r'<<(-?)\s*[\'"]?([A-Za-z_]\w*)[\'"]?')
CONSTANT = {'python': re.compile(r'^([A-Z][A-Z0-9_]+)\s*(?::[^=]*)?=(?!=)'),
            'script': re.compile(r'^(?:export\s+)?const\s+([A-Z][A-Z0-9_]+)\b')}
SAYS = {'long': 'an added comment of {n} lines', 'unit': 'an added comment holds a measure ({m})',
        'constants': 'a docstring names {n} constants of its module ({m})'}


def files(diff):
    """{path: [(line at head, text, added)]} of each new-side line the hunks show, for a path the diff names plainly."""
    out, path, at = {}, None, 0
    for line in diff.split('\n'):
        if line.startswith('+++ '):
            name = line[4:].split('\t')[0]
            path = name[2:] if name[:2] == 'b/' else None if name.startswith('"') or name == '/dev/null' else name
            if path:
                out.setdefault(path, [])
        elif line.startswith('--- ') or line.startswith('diff '):
            continue
        elif m := HUNK.match(line):
            at = int(m[1])
        elif path and line[:1] in ('+', ' '):
            out[path].append((at, line[1:], line[0] == '+'))
            at += 1
    return out


def comments(lang, lines):
    """[[(line, text, added)]] of each run of comment lines, a docstring or block comment counted whole."""
    runs, run, inside, heredoc = [], [], None, None
    previous = ''

    def close():
        nonlocal run
        if run:
            runs.append(run)
        run = []

    last = None
    for at, text, added in lines:
        stripped = text.strip()
        if last is not None and at != last + 1:
            inside, heredoc, previous = None, None, ''
            close()
        last = at
        if heredoc:
            if (text.lstrip('\t') if heredoc[0] else text) == heredoc[1]:
                heredoc = None
            previous = text
            continue
        if inside:
            run.append((at, text, added))
            if inside in text:
                inside = None
                close()
            continue
        if lang == 'python' and (m := TRIPLE.match(text)) and (at == 1 or previous.rstrip().endswith(':')):
            close()
            run = [(at, text, added)]
            if text.count(m[1]) < 2:
                inside = m[1]
            else:
                close()
        elif lang in ('python', 'shell') and stripped.startswith('#') and not (at == 1 and stripped.startswith('#!')):
            run.append((at, text, added))
        elif lang == 'script' and stripped.startswith('//'):
            run.append((at, text, added))
        elif lang == 'script' and (stripped.startswith('/*') or stripped.startswith('{/*')):
            close()
            run = [(at, text, added)]
            if '*/' not in stripped[2:]:
                inside = '*/'
            else:
                close()
        else:
            close()
            if lang == 'shell' and (h := HEREDOC.search(text)):
                heredoc = (h[1] == '-', h[2])
        if stripped:
            previous = text
    close()
    return runs


def flags(diff):
    """[Flag] of every added comment that breaks one of the std-01 signals, in the order the diff shows them."""
    out = []
    for path, lines in files(diff).items():
        lang = LANGUAGES.get(Path(path).suffix.lower())
        if not lang:
            continue
        constants = {m[1] for _, t, _ in lines if lang in CONSTANT and (m := CONSTANT[lang].match(t))}
        for run in comments(lang, lines):
            added = [(at, t) for at, t, a in run if a]
            if not added:
                continue
            first, body = added[0][0], '\n'.join(t for _, t in added)
            quoted = next((t.strip() for _, t in added if t.strip() not in ('', '"""', "'''", '/**', '/*', '*/')), '')
            if len(added) > LONG:
                out.append(Flag(path, first, 'long', SAYS['long'].format(n=len(added)) + f': {quoted}'))
            if m := UNIT.search(body):
                out.append(Flag(path, first, 'unit', SAYS['unit'].format(m=m[0]) + f': {quoted}'))
            opener = run[0][1].strip()
            if opener.startswith(('"""', "'''", 'r"""', '/**')) or TRIPLE.match(run[0][1]):
                named = sorted(c for c in constants if re.search(rf'\b{re.escape(c)}\b', body))
                if len(named) >= 3:
                    out.append(Flag(path, first, 'constants',
                                    SAYS['constants'].format(n=len(named), m=', '.join(named[:5])) + f': {quoted}'))
    return out


def shown(path):
    return path if PLAIN_PATH.fullmatch(path) else json.dumps(path)


def render(found):
    return ''.join(f'MINOR std-01 {shown(f.path)}:{f.line} {f.rule}: {json.dumps(f.text[:160])}\n' for f in found)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print('usage: comment_flags.py DIFF', file=sys.stderr)
        return 2
    try:
        text = Path(argv[0]).read_bytes().decode('utf-8')
    except (OSError, UnicodeDecodeError):
        return 0
    print(render(flags(text)), end='')
    return 0


if __name__ == '__main__':
    sys.exit(main())
