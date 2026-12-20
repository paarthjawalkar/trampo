#!/usr/bin/env python3
"""A crash in one gate check is skipped alone: the checks after it still run and can refuse (#135)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402
import event  # noqa: E402
import hooks  # noqa: E402
import testenv  # noqa: E402

GATES = 'gated_commands:\n  send to client: deliver\\.sh\n'
SEND = './deliver.sh sessions/refund-letter/reply.txt'


class CrashInOneCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = testenv.workspace(Path(self.tmp.name) / 'ws', 'git', 'Robin Vale', GATES)
        self.env = mock.patch.dict(os.environ, {'TRAMPO_USER': 'Robin Vale'})
        self.env.start()
        with contextlib.redirect_stdout(io.StringIO()):
            event.main(['open', '--ws', str(self.ws), '--kind', 'card', '--subject', 'refund-letter', '--session', 'c1'])

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def gate(self, cmd, *said):
        return hooks.gate_why({'tool_name': 'Bash', 'tool_input': {'command': cmd}, 'cwd': str(self.ws), 'session_id': 'c1',
                               'transcript_path': testenv.sitting(self.ws, 'c1', *said)})

    def logged(self):
        return [json.loads(line) for line in (common.state_dir(self.ws) / 'hook-log.jsonl').read_text().splitlines()]

    def test_a_crash_in_an_earlier_check_does_not_skip_a_later_check_that_refuses(self):
        # control_why runs before gated_why: a crash in it used to take the gated action with it
        with mock.patch.object(hooks, 'control_why', side_effect=TypeError('boom')):
            why = self.gate(SEND, ('human', 'please draft the refund-letter reply'))
        self.assertIn('needs a yes', why)

    def test_the_skipped_check_is_logged_by_name_and_its_input_is_not(self):
        with mock.patch.object(hooks, 'control_why', side_effect=TypeError('boom')):
            self.gate(SEND, ('human', 'please draft the refund-letter reply'))
        crashed = [row for row in self.logged() if row.get('check') == 'control']
        self.assertEqual((crashed[-1]['hook'], crashed[-1]['error']), ('gate', 'TypeError'))
        self.assertNotIn('command', crashed[-1])

    def test_a_call_no_check_can_refuse_is_still_let_through(self):
        with mock.patch.object(hooks, 'control_why', side_effect=TypeError('boom')):
            self.assertIsNone(self.gate('ls', ('human', 'what is in here')))

    def test_every_check_still_decides_when_none_crashes(self):
        self.assertIn('needs a yes', self.gate(SEND, ('human', 'please draft the refund-letter reply')))
        self.assertIsNone(self.gate('ls', ('human', 'what is in here')))


if __name__ == '__main__':
    unittest.main()
