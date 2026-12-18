#!/usr/bin/env python3
"""A push of card code with no passing check, or one that adds stubs, is written to the card's record. Only `push-proof: block`
and `card-check: block` stop one."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402
import common  # noqa: E402
import event  # noqa: E402
import hooks  # noqa: E402
import pushcheck  # noqa: E402
from test_card_check import record  # noqa: E402

SH = testenv.sh


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.ws = testenv.workspace(self.top / 'ws')
        self.remote = self.top / 'remote.git'
        SH(self.top, 'git', 'init', '-q', '--bare', '-b', 'main', str(self.remote))
        self.repo = self.top / 'code'
        SH(self.top, 'git', 'clone', '-q', str(self.remote), str(self.repo))
        SH(self.repo, 'git', 'config', 'user.name', 'Dev')
        SH(self.repo, 'git', 'config', 'user.email', 'dev@example.invalid')
        SH(self.repo, 'git', 'checkout', '-q', '-b', 'main')
        self.commit('app/base.py', 'x = 1\n')
        SH(self.repo, 'git', 'push', '-q', '-u', 'origin', 'main')
        SH(self.repo, 'git', 'checkout', '-q', '-b', 'feature')
        with contextlib.redirect_stdout(io.StringIO()):
            event.main(['open', '--ws', str(self.ws), '--kind', 'card', '--subject', 'refund-letter', '--session', 'c1'])
        common.sitting_workspace('c1', self.ws)

    def tearDown(self):
        self.tmp.cleanup()

    def commit(self, name, text):
        f = self.repo / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f.read_text() + text if f.exists() else text)
        SH(self.repo, 'git', 'add', name)
        SH(self.repo, 'git', 'commit', '-q', '-m', 'change')
        return SH(self.repo, 'git', 'rev-parse', '--short', 'HEAD')

    def report(self, *lines):
        d = self.ws / 'sessions' / 'refund-letter'
        d.mkdir(parents=True, exist_ok=True)
        (d / 'qa-report.md').write_text('\n'.join(lines) + '\n')

    def proved(self):
        self.report(f'## Pass 1, 2026-12-16 01:01 UTC, base abc1234 head {SH(self.repo, "git", "rev-parse", "HEAD")}', '', 'Verdict: PASS')

    def push(self, cmd='git push -u origin feature', cwd=None):
        return hooks.gate({'tool_name': 'Bash', 'tool_input': {'command': cmd}, 'cwd': str(cwd or self.repo), 'session_id': 'c1'})

    def log(self):
        f = self.ws / 'sessions' / 'refund-letter' / 'push-log.md'
        return f.read_text() if f.exists() else ''


class Pushes(Case):
    def test_no_passing_check_is_logged_and_not_stopped(self):
        sha = self.commit('app/a.py', 'y = 2\n')
        self.assertIsNone(self.push())
        self.assertIn(f'Pushed feature at {sha} with no passing check on record.', self.log())

    def test_the_first_verdict_does_not_count(self):
        self.report('Verdict: PASS', 'Verdict: FAIL')
        self.commit('app/a.py', 'y = 2\n')
        self.push()
        self.assertIn('no passing check', self.log())

    def test_stubs_are_logged_with_places(self):
        sha = self.commit('app/a.py', 'a = 1\nuse_fake_clock = True\nmockUser = 3\nstubborn = 1\n')
        self.proved()
        self.assertIsNone(self.push())
        self.assertIn(f'Pushed feature at {sha} adding stubs in 2 places: app/a.py:2, app/a.py:3', self.log())

    def test_test_files_are_not_stubs(self):
        self.commit('tests/a.py', 'mock = 1\n')
        self.commit('app/b_test.py', 'fake = 1\n')
        self.commit('app/c.spec.ts', 'stub = 1\n')
        self.proved()
        self.push()
        self.assertEqual('', self.log())

    def test_proof_and_no_stubs_writes_nothing(self):
        self.commit('app/a.py', 'y = 2\n')
        self.report('## Pass 1, 2026-12-16 01:01 UTC, base abc1234 head ' + SH(self.repo, 'git', 'rev-parse', 'HEAD'), 'Verdict: FAIL',
                    '## Pass 2, 2026-12-16 01:02 UTC, base abc1234 head ' + SH(self.repo, 'git', 'rev-parse', 'HEAD'), 'Verdict: PASS')
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    def test_at_most_ten_places(self):
        self.commit('app/a.py', ''.join(f'fake_{i} = 1\n' for i in range(12)))
        self.proved()
        self.push()
        self.assertIn('adding stubs in 12 places', self.log())
        self.assertEqual(10, self.log().count('app/a.py:'))

    def test_the_workspace_own_repository_is_left_to_the_pre_push_hook(self):
        self.push('git push', cwd=self.ws)
        self.assertEqual('', self.log())

    def test_a_command_that_is_not_a_push_writes_nothing(self):
        self.commit('app/a.py', 'y = 2\n')
        self.push('git log --oneline')
        self.push('echo git push')
        self.assertEqual('', self.log())

    def test_nothing_new_to_push_writes_nothing(self):
        SH(self.repo, 'git', 'checkout', '-q', 'main')
        self.push('git push')
        self.assertEqual('', self.log())


class Proof(Case):
    BLOCK = 'hooks:\n  push-proof: block\n'

    def mode(self, text=BLOCK):
        f = self.ws / 'workspace.yaml'
        f.write_text(f.read_text() + text)

    def head(self):
        return SH(self.repo, 'git', 'rev-parse', 'HEAD')

    def passed(self, *heads, verdict='Verdict: PASS'):
        lines = []
        for i, h in enumerate(heads, 1):
            lines += [f'## Pass {i}, 2026-12-16 01:0{i} UTC, base abc1234 head {h}', '', 'Verdict: FAIL' if i < len(heads) else verdict, '']
        self.report(*lines)

    def test_a_pass_for_the_pushed_head_goes_ahead_in_block_mode(self):
        self.mode()
        self.commit('app/a.py', 'y = 2\n')
        self.passed(self.head())
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    def test_a_prefix_of_seven_characters_matches(self):
        self.mode()
        self.commit('app/a.py', 'y = 2\n')
        self.passed(self.head()[:7])
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    def test_a_head_written_in_backticks_matches(self):
        self.mode()
        self.commit('app/a.py', 'y = 2\n')
        self.report(f'## Pass 1, 2026-12-16 01:01 UTC, base abc1234 head `{self.head()[:7]}`', '', 'Verdict: PASS')
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    def test_push_proof_off_checks_nothing_and_writes_nothing(self):
        self.mode('hooks:\n  push-proof: off\n')
        self.commit('app/a.py', 'y = 2\n')
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    def test_a_prefix_shorter_than_seven_does_not_match(self):
        self.mode()
        self.commit('app/a.py', 'y = 2\n')
        self.passed(self.head()[:6])
        self.assertTrue(self.push())

    def test_a_pass_for_an_earlier_head_refuses_a_later_commit(self):
        self.mode()
        self.commit('app/a.py', 'y = 2\n')
        self.passed(self.head())
        sha = self.commit('app/a.py', 'z = 3\n')
        why = self.push()
        self.assertIn(f'No passing check on record for {sha}. Run QA on this head, or record a skip and get an approver\'s yes.', why)
        self.assertIn(f'Refused feature at {sha}: no passing check for this head.', self.log())
        self.assertNotIn('Pushed', self.log())

    def test_the_last_pass_head_counts_not_the_first(self):
        self.mode()
        self.commit('app/a.py', 'y = 2\n')
        first = self.head()
        self.commit('app/a.py', 'z = 3\n')
        self.passed(first, self.head())
        self.assertIsNone(self.push())
        SH(self.repo, 'git', 'reset', '-q', '--hard', first)
        self.assertTrue(self.push())

    def test_in_the_default_mode_the_push_goes_ahead_and_names_the_checked_head(self):
        self.commit('app/a.py', 'y = 2\n')
        checked = self.head()[:7]
        self.passed(self.head())
        sha = self.commit('app/a.py', 'z = 3\n')
        self.assertIsNone(self.push())
        self.assertIn(f'Pushed feature at {sha} with no passing check on record. The last pass checked {checked}.', self.log())

    def test_an_approved_skip_goes_ahead_and_is_logged(self):
        self.mode()
        self.report('## Pass 1, 2026-12-16 01:01 UTC, base abc1234 head abc1234', '',
                    'Verdict: SKIPPED: no way to check it now, runs only on the test site')
        sid = common.active(self.ws, 'c1')[0]
        common.append(self.ws, sid, {'ev': 'approve', 'gate': event.SKIP_GATE, 'by': 'Robin Vale', 'via': 'typed', 'key': 'refund-letter'})
        sha = self.commit('app/a.py', 'y = 2\n')
        self.assertIsNone(self.push())
        self.assertIn(f'Pushed feature at {sha} on an approved skip: no way to check it now, runs only on the test site.', self.log())

    def test_a_skip_with_no_approval_is_refused(self):
        self.mode()
        self.report('Verdict: SKIPPED: no way to check it now, runs only on the test site')
        self.commit('app/a.py', 'y = 2\n')
        self.assertTrue(self.push())

    def test_an_unreadable_target_is_logged_not_refused_in_block_mode(self):
        self.mode()
        self.assertIsNone(self.push('git push origin $BRANCH'))
        self.assertIn('Pushed with no check read: ', self.log())

    def test_a_spent_deadline_is_logged_not_refused_in_block_mode(self):
        self.mode()
        self.commit('app/a.py', 'y = 2\n')
        self.assertEqual([], pushcheck.run(self.ws, 'refund-letter', 'git push -u origin feature', str(self.repo), deadline=0, mode='block'))
        self.assertIn('the check ran out of time', self.log())


class Order(Case):
    def test_a_command_the_gate_refuses_writes_nothing(self):
        inside = self.ws / 'nested'
        SH(self.top, 'git', 'clone', '-q', str(self.remote), str(inside))
        SH(inside, 'git', 'checkout', '-q', '-b', 'feature')
        (inside / 'a.py').write_text('y = 2\n')
        SH(inside, 'git', 'add', 'a.py')
        SH(inside, 'git', '-c', 'user.name=Dev', '-c', 'user.email=dev@example.invalid', 'commit', '-q', '-m', 'change')
        self.assertTrue(self.push('git push --no-verify origin feature', cwd=inside))
        self.assertEqual('', self.log())
        self.assertIsNone(self.push('git push origin feature', cwd=inside))
        self.assertIn('no passing check', self.log())


class Budget(Case):
    def test_a_spent_deadline_is_logged_as_unread(self):
        self.commit('app/a.py', 'y = 2\n')
        pushcheck.run(self.ws, 'refund-letter', 'git push -u origin feature', str(self.repo), deadline=0)
        self.assertIn('Pushed with no check read: the check ran out of time.', self.log())


class Settings(Case):
    def test_defaults(self):
        self.assertEqual((['mock', 'fake', 'stub'], ['test*', '*test', '*tests', '*spec']), pushcheck.settings(self.ws))

    def test_a_team_replaces_both_lists(self):
        f = self.ws / 'workspace.yaml'
        f.write_text(f.read_text() + 'push_check:\n  stub_words:\n    - placeholder\n  test_names:\n    - e2e*\n')
        self.commit('app/a.py', 'mock = 1\nplaceholder = 2\n')
        self.commit('e2e/b.py', 'placeholder = 1\n')
        self.proved()
        self.push()
        self.assertIn('adding stubs in 1 places: app/a.py:2', self.log())


class Unread(Case):
    def test_a_target_built_at_run_time(self):
        self.assertIsNone(self.push('git push origin $BRANCH'))
        self.assertIn('Pushed with no check read: ', self.log())

    def test_a_git_error(self):
        self.assertIsNone(self.push('git push origin nosuchbranch'))
        self.assertIn('Pushed with no check read: ', self.log())

    def test_an_exception_is_logged_as_unread_and_never_fails_the_call(self):
        self.commit('app/a.py', 'y = 2\n')
        orig, pushcheck.added = pushcheck.added, lambda *a, **k: 1 / 0
        try:
            self.assertIsNone(self.push())
        finally:
            pushcheck.added = orig
        self.assertIn('Pushed with no check read: ', self.log())
        rows = [json.loads(l) for l in (self.ws / '.trampo' / 'state' / 'hook-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(r.get('hook') == 'push-check' for r in rows))




class Delete(Case):
    def test_a_colon_delete_is_skipped_like_delete_whatever_is_unpushed(self):
        f = self.ws / 'workspace.yaml'
        f.write_text(f.read_text() + 'hooks:\n  push-proof: block\n')
        self.commit('app/a.py', 'y = 2\n')
        for cmd in ('git push origin :old', 'git push origin :a :b'):
            self.assertIsNone(self.push(cmd), cmd)
        self.assertEqual('', self.log())
        self.assertTrue(self.push('git push origin feature :old'))


class CardCheck(Case):
    SHORT = ['| 1 | Export | R1; R2 | ok; logs | 120 | 1 | | | |']

    def record(self, text):
        d = self.ws / 'sessions' / 'refund-letter'
        d.mkdir(parents=True, exist_ok=True)
        (d / 'session.md').write_text(text)

    def ready(self, **mode):
        f = self.ws / 'workspace.yaml'
        f.write_text(f.read_text() + 'hooks:\n  push-proof: off\n' + ''.join(f'  {k}: {v}\n' for k, v in mode.items()))
        self.commit('app/a.py', 'y = 2\n')

    def test_block_refuses_a_push_for_a_card_with_gaps_and_names_them(self):
        self.ready(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        why = self.push()
        self.assertIn('card check', why)
        self.assertIn('Goal list, row 1', why)
        self.assertIn('3 to 5 criteria', why)
        self.assertIn('Refused a push', self.log())

    def test_log_lets_the_push_through_and_writes_the_line(self):
        self.ready(**{'card-check': 'log'})
        self.record(record(goal=self.SHORT))
        self.assertIsNone(self.push())
        self.assertIn('Pushed. The card check', self.log())
        self.assertIn('card check', self.log())
        self.assertIn('Goal list, row 1', self.log())

    def test_the_default_is_log(self):
        self.ready()
        self.record(record(goal=self.SHORT))
        self.assertIsNone(self.push())
        self.assertIn('card check', self.log())

    def test_a_pass_goes_through_under_block_and_writes_nothing(self):
        self.ready(**{'card-check': 'block'})
        self.record(record())
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    def test_block_recomputes_so_a_forged_verdict_line_does_not_pass(self):
        self.ready(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT, verdict='Card check: PASS'))
        self.assertTrue(self.push())

    def test_block_refuses_a_card_whose_record_is_missing_and_says_so(self):
        self.ready(**{'card-check': 'block'})
        why = self.push()
        self.assertIn('sessions/refund-letter/session.md', why)

    def test_log_writes_nothing_for_a_card_with_no_record(self):
        self.ready(**{'card-check': 'log'})
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    def test_off_checks_nothing(self):
        self.ready(**{'card-check': 'off'})
        self.record(record(goal=self.SHORT))
        self.assertIsNone(self.push())
        self.assertEqual('', self.log())

    UNREAD = ('git push --all', 'git push --tags', 'git push --mirror', 'git push origin $B', 'git push origin feature:refs/heads/x*')

    def test_block_refuses_a_push_the_check_reads_only_partly(self):
        self.ready(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        for cmd in self.UNREAD:
            why = self.push(cmd)
            self.assertIn('card check', why or '', cmd)
            self.assertIn('Goal list, row 1', why, cmd)

    def test_block_lets_a_partly_read_push_through_when_the_card_check_passes(self):
        self.ready(**{'card-check': 'block'})
        self.record(record())
        for cmd in self.UNREAD:
            self.assertIsNone(self.push(cmd), cmd)

    def test_log_and_off_let_a_partly_read_push_through(self):
        self.ready(**{'card-check': 'log'})
        self.record(record(goal=self.SHORT))
        self.assertIsNone(self.push('git push --all'))

    def test_a_push_that_raises_inside_the_review_is_refused_under_block(self):
        self.ready(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        orig = pushcheck.resolve
        pushcheck.resolve = lambda *a: 1 / 0
        try:
            why = self.push()
        finally:
            pushcheck.resolve = orig
        self.assertIn('card check', why or '')

    def test_the_workspace_own_repository_stays_exempt_under_block(self):
        self.ready(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        self.assertIsNone(self.push('git push', cwd=self.ws))

    def test_an_unreadable_record_is_worded_as_unread_in_the_log(self):
        self.ready(**{'card-check': 'log'})
        self.record('# nothing\n')
        self.assertIsNone(self.push())
        self.assertIn('could not read the record', self.log())
        self.assertNotIn('not PASS', self.log())

    def test_a_line_is_written_once_per_card_log(self):
        self.ready(**{'card-check': 'log'})
        self.record(record(goal=self.SHORT))
        self.push()
        self.commit('app/b.py', 'z = 3\n')
        self.push()
        self.assertEqual(1, self.log().count('Goal list, row 1'))
        self.record('# nothing\n')
        self.push()
        self.commit('app/c.py', 'w = 4\n')
        self.push()
        self.assertEqual(1, self.log().count('could not read the record'))


    NO_NEW = ('git push origin feature:other', 'git push -f origin main~0:feature', 'git push origin feature:refs/tags/v1',
              'git push origin feature')

    def sent(self, **mode):
        self.ready(**mode)
        SH(self.repo, 'git', 'push', '-q', 'origin', 'feature')

    def test_block_refuses_a_push_that_carries_no_new_commit(self):
        self.sent(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        for cmd in self.NO_NEW:
            why = self.push(cmd)
            self.assertIn('card check', why or '', cmd)
            self.assertIn('Goal list, row 1', why, cmd)

    def test_block_lets_a_push_that_carries_no_new_commit_through_when_the_card_check_passes(self):
        self.sent(**{'card-check': 'block'})
        self.record(record())
        for cmd in self.NO_NEW:
            self.assertIsNone(self.push(cmd), cmd)

    def test_log_writes_the_card_line_for_a_push_that_carries_no_new_commit(self):
        self.sent(**{'card-check': 'log'})
        self.record(record(goal=self.SHORT))
        self.assertIsNone(self.push('git push origin feature:other'))
        self.assertIn('The card check', self.log())

    def test_the_workspace_own_repository_is_never_refused_even_for_a_partly_read_push(self):
        self.ready(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        for cmd in ('git push --all', 'git push --tags', 'git push origin $B', 'git push origin feature:other'):
            self.assertIsNone(self.push(cmd, cwd=self.ws), cmd)
        self.assertNotIn('Refused', self.log())

    def test_a_partly_read_push_from_a_folder_that_is_no_repository_is_refused(self):
        self.ready(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        plain = self.top / 'plain'
        plain.mkdir()
        for cmd in ('git push --all', 'git push origin feature'):
            self.assertIn('card check', self.push(cmd, cwd=plain) or '', cmd)

    def test_a_colon_delete_is_never_refused_by_the_card_check(self):
        self.sent(**{'card-check': 'block'})
        self.record(record(goal=self.SHORT))
        self.assertIsNone(self.push('git push origin :old'))
        self.assertIsNone(self.push('git push --delete origin old'))


if __name__ == '__main__':
    unittest.main()
