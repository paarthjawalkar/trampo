#!/usr/bin/env python3
"""Pi is not a supported runtime: nothing ships for it, no doc names it as supported, and no Pi-shaped transcript,
folder or variable is read as the place a person's yes comes from."""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402,F401
import approval  # noqa: E402
import hooks  # noqa: E402
import runtime  # noqa: E402

ROOT = HERE.parent.parent
# history keeps its words: the changelog and the decisions log say what was and why it went
HISTORY = {ROOT / 'CHANGELOG.md', ROOT / 'docs' / 'decisions.md'}
PI = re.compile(r'\bPi\b')


class NothingShips(unittest.TestCase):
    def test_no_pi_package_or_extension(self):
        self.assertFalse((ROOT / 'pi').exists())
        self.assertFalse((ROOT / 'package.json').exists())

    def test_no_doc_names_pi(self):
        docs = [ROOT / 'README.md', ROOT / 'AGENTS.md', *ROOT.glob('docs/**/*.md'), *ROOT.glob('core/**/*.md'),
                *ROOT.glob('modules/**/*.md')]
        named = [str(p.relative_to(ROOT)) for p in docs if p not in HISTORY and PI.search(p.read_text(encoding='utf-8'))]
        self.assertEqual(named, [])


class NoPiTranscript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_pi_shaped_typed_record_is_not_a_typed_input(self):
        text = '\n'.join(json.dumps(e) for e in (
            {'type': 'session', 'id': 'sit-1'},
            {'type': 'custom', 'customType': 'trampo-typed', 'data': {'sha': approval.sha('yes')}},
            {'type': 'message', 'message': {'role': 'user', 'content': 'yes'}, 'timestamp': '2026-12-20T00:00:00Z'}))
        self.assertEqual(approval.typed(text), [])

    def test_a_claude_typed_line_still_counts(self):
        line = json.dumps({'type': 'user', 'origin': {'kind': 'human'}, 'message': {'role': 'user', 'content': 'yes'},
                           'timestamp': '2026-12-20T00:00:00Z', 'sessionId': 'sit-1'})
        self.assertEqual([t['text'] for t in approval.typed(line)], ['yes'])

    def test_no_pi_folder_is_a_transcript_root(self):
        pi = Path(self.tmp.name) / 'pi-agent'
        with mock.patch.dict(os.environ, {'PI_CODING_AGENT_DIR': str(pi), 'PI_CODING_AGENT': '1', 'PI_SESSION_ID': 'x'}):
            roots = approval.transcripts_dirs()
        self.assertTrue(roots)
        self.assertFalse(any(str(r).startswith(os.path.realpath(pi)) for r in roots), roots)

    def test_only_the_claude_folder_spelling_is_read(self):
        ws = Path(self.tmp.name) / 'ws'
        ws.mkdir()
        dirs = approval.project_dirs(ws, top=self.tmp.name)
        self.assertFalse(any(d.name.startswith('--') for d in dirs), dirs)

    def test_a_timestamp_prefixed_file_is_not_a_sittings_transcript(self):
        ws = Path(self.tmp.name) / 'ws'
        ws.mkdir()
        top = Path(self.tmp.name) / 'top'
        folder = top / re.sub(r'[^A-Za-z0-9]', '-', os.path.realpath(ws))
        folder.mkdir(parents=True)
        (folder / '20261220T000000_sit-1.jsonl').write_text('planted')
        self.assertEqual(approval.sitting_transcripts(ws, 'sit-1', top=top), [])
        (folder / 'sit-1.jsonl').write_text('real')
        self.assertEqual(approval.sitting_transcripts(ws, 'sit-1', top=top), ['real'])

    def test_the_pi_session_variable_names_no_transcript(self):
        f = Path(self.tmp.name) / 'x.jsonl'
        with mock.patch.dict(os.environ, {'PI_SESSION_FILE': str(f)}):
            self.assertEqual(hooks.given_transcripts({}), [])


class NoPiRuntime(unittest.TestCase):
    def test_pi_is_an_unknown_runtime(self):
        rows, why = runtime.sessions('pi')
        self.assertIsNone(rows)
        self.assertNotIn('not supported', why)
        self.assertIn('no list of background sessions', why)


if __name__ == '__main__':
    unittest.main()
