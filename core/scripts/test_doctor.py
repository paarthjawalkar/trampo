#!/usr/bin/env python3
"""The health check: what fails, what only warns, and what it can rebuild from the journal."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402
import doctor  # noqa: E402
import event  # noqa: E402

ENTRY = '## Exports run at night (2026-01-05, billing-export)\n\nThe export job starts at 02:00.\n**How to apply:** look after 03:00.\n'


class Case(unittest.TestCase):
    storage = 'git'
    extra = ''

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = testenv.workspace(Path(self.tmp.name) / 'ws', self.storage, extra=self.extra)
        self.put('memory.md', '# Memory\n\n## Categories\n\n| File | Subject | Read trigger |\n|---|---|---|\n'
                 '| `memory/shared/shared.md` | Shared facts | Before any work |\n')
        self.put('memory/shared/shared.md', '| `memory/shared/tools.md` | Tools | Before using a tool |\n')
        self.put('memory/shared/tools.md', ENTRY)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text):
        f = self.ws / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def check(self, **kw):
        return doctor.check(self.ws, **kw)

    def assertIn_any(self, needle, lines):
        self.assertTrue(any(needle in l for l in lines), f'{needle!r} not in {lines}')


class Basics(Case):
    def test_a_seeded_workspace_is_clean(self):
        self.assertEqual(self.check(), ([], []))

    def test_the_label_check_is_daily_weekly_monthly_or_ad_hoc_and_nothing_else(self):
        head = f'storage: git\ncore_version: {testenv.VERSION}\n'
        for word, bad in (('daily', False), ('weekly', False), ('monthly', False), ('ad hoc', False), ('ad-hoc', False),
                          ('fortnightly', True), ('0', True), ('', True)):
            with self.subTest(word=word):
                self.put('workspace.yaml', head + f'label_check: {word}\n')
                fails = self.check()[0]
                self.assertEqual(any('label_check' in f for f in fails), bad, fails)

    def test_the_seed_asks_for_a_weekly_label_check_and_passes_the_health_check(self):
        seed = (HERE.parent / 'seeds' / 'workspace.yaml').read_text()
        self.assertRegex(seed, r'(?m)^label_check: weekly\b')
        self.put('workspace.yaml', seed.replace('core_version: 0.10.0', f'core_version: {testenv.VERSION}'))
        self.assertEqual([f for f in self.check()[0] if 'label_check' in f], [])

    def test_owner_validation_off_with_no_recorded_decision_is_reported(self):
        head = f'storage: git\ncore_version: {testenv.VERSION}\n'
        self.put('workspace.yaml', head + 'owner_validation: off\n')
        fails, warns = self.check()
        self.assertIn_any('owner validation is off with no recorded decision', warns)
        self.assertEqual(fails, [])
        self.put('workspace.yaml', head + 'owner_validation: off\ndecisions:\n  owner_validation: the owner reviews on the code host\n')
        self.assertEqual(self.check(), ([], []))
        self.put('workspace.yaml', head + 'owner_validation: maybe\n')
        self.assertIn_any('owner_validation is', self.check()[0])

    def test_the_seed_turns_the_owner_validation_gate_on(self):
        import common
        seed = (HERE.parent / 'seeds' / 'workspace.yaml').read_text()
        self.assertEqual(common.parse_yaml(seed).get('owner_validation'), 'on')

    def test_the_version_pin_and_the_storage_kind_are_failures(self):
        self.put('workspace.yaml', 'storage: tape\ncore_version: 0.0.1\n')
        fails, _ = self.check()
        self.assertIn_any('storage must be files or git', fails)
        self.assertIn_any('core version mismatch', fails)

    def test_a_gated_command_with_no_approver_is_a_failure(self):
        self.put('workspace.yaml', f'storage: git\ncore_version: {testenv.VERSION}\ngated_commands:\n  send: deliver\\.sh\n')
        self.assertIn_any('nobody can approve', self.check()[0])

    def test_a_symbolic_link_is_never_followed(self):
        (self.ws / 'memory' / 'link.md').symlink_to(self.ws / 'memory.md')
        self.assertIn_any('symbolic link', self.check()[0])

    def test_size_and_routing_only_warn(self):
        self.put('workspace.yaml', f'storage: git\ncore_version: {testenv.VERSION}\ncaps:\n  file_words: 5\n  index_words: 5\n')
        self.put('memory/shared/unlisted.md', ENTRY)
        fails, warns = self.check()
        self.assertEqual(fails, [])
        self.assertIn_any('memory/shared/tools.md has', warns)
        self.assertIn_any('memory.md has', warns)
        self.assertIn_any('memory/shared/unlisted.md is in no index', warns)

    def test_a_claim_about_live_state_needs_its_stamp(self):
        self.put('memory/shared/tools.md', '## The night export is disabled (2026-01-05, billing-export)\n\nOff.\n**How to apply:** ask.\n')
        self.assertIn_any('claims live state', self.check()[0])
        self.put('memory/shared/tools.md', '## The night export is disabled (2026-01-05, billing-export)\n\nOff.\n'
                 'As of 2026-01-05 (billing-export); re-check: crontab -l\n**How to apply:** ask.\n')
        self.assertEqual(self.check()[0], [])

    def test_text_that_looks_personal_warns_and_a_secret_warns_on_git(self):
        self.put('sessions/a/session.md', 'Call 555-010-1234 or write to sam@example.org\npassword = hunter2hunter2\n')
        fails, warns = self.check()
        self.assertEqual(fails, [])
        self.assertIn_any('an email address', warns)
        self.assertIn_any('a password assignment', warns)


class Files(Case):
    storage = 'files'

    def journal(self, rel, text):
        src = Path(self.tmp.name) / 'draft'
        src.write_text(text)
        with mock.patch.dict(os.environ, {'TRAMPO_USER': 'Sam Okoro'}), mock.patch('builtins.print'):
            event.main(['journal', '--ws', str(self.ws), '--sid', 's1', '--path', rel, '--from', str(src)])

    def test_a_hand_edit_fails_until_a_person_decides(self):
        self.journal('memory/shared/tools.md', ENTRY)
        self.assertEqual(self.check()[0], [])
        self.put('memory/shared/tools.md', ENTRY + 'by hand\n')
        self.assertIn_any('differs from its journal', self.check()[0])

    def test_rebuild_puts_back_only_what_is_missing(self):
        self.journal('memory/shared/tools.md', ENTRY)
        (self.ws / 'memory/shared/tools.md').unlink()
        self.assertIn_any('differs from its journal', self.check()[0])
        self.assertEqual(self.check(rebuild=True)[0], [])
        self.assertEqual((self.ws / 'memory/shared/tools.md').read_text(), ENTRY)

    def test_a_secret_in_a_shared_folder_is_a_failure(self):
        self.put('sessions/a/session.md', 'password = hunter2hunter2\n')
        self.assertIn_any('Nothing sensitive', self.check()[0])

    def test_an_unreadable_ledger_line_is_a_failure(self):
        self.put('telemetry/events/s9.jsonl', 'not json\n')
        self.assertIn_any('unreadable ledger line', self.check()[0])


class Reviews(Case):
    BODY = '## Repeated causes\n\nNone found, 1 session compared.\n\n## Standing warnings\n\nThe health check printed none.\n'

    def setUp(self):
        super().setUp()
        event.main(['emit', '--ws', str(self.ws), '--sid', 's1', '--kind', 'card', '--ev', 'start', '--subject', 'billing-export'])
        event.main(['emit', '--ws', str(self.ws), '--sid', 's1', '--kind', 'card', '--ev', 'end', '--outcome', 'done',
                    '--goal-met', 'the export ran and its row count matched'])
        self.line = event.stats_lines(doctor.load_events(self.ws)[0])[0]

    def test_a_review_that_quotes_the_totals_line_passes_and_a_fresh_copy_recounts_it(self):
        self.put('retros/2026-01-12.md', f'# Review\n\n`{self.line}`\n\n{self.BODY}')
        self.assertEqual(self.check()[0], [])
        copy = Path(self.tmp.name) / 'clone'
        testenv.sh(self.tmp.name, 'cp', '-R', str(self.ws), str(copy))
        self.assertEqual(doctor.check(copy)[0], [])

    def test_a_review_with_no_totals_line_or_one_the_ledger_does_not_give_fails(self):
        self.put('retros/2026-01-12.md', f'# Review\n\n{self.BODY}')
        self.assertIn_any('quotes no totals line', self.check()[0])
        self.put('retros/2026-01-12.md', f"# Review\n\n`{self.line.replace('1 sessions ended', '4 sessions ended')}`\n\n{self.BODY}")
        self.assertIn_any('does not match the ledger', self.check()[0])

    def test_only_the_newest_review_is_recounted_and_each_needs_its_two_sections(self):
        self.put('retros/2026-01-05.md', f'# Review\n\nwritten before the totals line\n\n{self.BODY}')
        self.put('retros/2026-01-12.md', f'# Review\n\n`{self.line}`\n\n## Repeated causes\n\nNone found.\n')
        fails = self.check()[0]
        self.assertIn_any('retros/2026-01-12.md has no "Standing warnings" section', fails)
        self.assertFalse(any('2026-01-05' in f for f in fails), fails)


class Improvements(Case):
    HEAD = '| edit | date | measure | by how much | verdict | cohorts |\n| --- | --- | --- | --- | --- | --- |\n'
    GOOD = '| shorter close note | 2026-01-05 | blocks per session | 20% fewer | helped | 24 before, 31 after |\n'

    def table(self, *rows):
        self.put('memory/dev/improvements.md', self.HEAD + ''.join(rows))
        return [f for f in self.check()[0] if 'improvements' in f]

    def test_a_complete_row_passes(self):
        self.assertEqual(self.table(self.GOOD), [])

    def test_a_row_with_no_cohort_sizes_is_named(self):
        got = self.table('| shorter close note | 2026-01-05 | blocks per session | 20% fewer | helped |  |\n')
        self.assertEqual(len(got), 1)
        self.assertIn('"shorter close note"', got[0])
        self.assertIn('the cohort sizes', got[0])

    def test_a_row_with_one_cohort_size_is_still_named(self):
        self.assertIn('the cohort sizes', self.table('| a | 2026-01-05 | m | 1% | hurt | 24 |\n')[0])

    def test_a_row_lacking_its_date_measure_amount_or_verdict_says_each(self):
        got = self.table('| a |  |  |  |  | 3 and 4 |\n')[0]
        for lack in ('its date', 'the measure it should move', 'by how much', 'a verdict'):
            self.assertIn(lack, got)

    def test_a_verdict_outside_the_five_is_not_a_verdict(self):
        self.assertIn('a verdict', self.table('| a | 2026-01-05 | m | 1% | probably fine | 3 and 4 |\n')[0])

    def test_each_bad_row_is_named_and_the_good_one_is_not(self):
        got = self.table(self.GOOD, '| bad one | 2026-01-05 | m | 1% | helped |  |\n')
        self.assertEqual(len(got), 1)
        self.assertIn('bad one', got[0])


class Findings(Case):
    SETUP = ('sources:\n  in: web-app\n  out: sandbox\nranks:\n  - critical\nguards:\n  - no-production\nproof: reproduction\n'
             'output: item\ninterval: 60\ncap: 5\n')

    def slot_lists(self, *sources):
        rows = ''.join(f'{{"source": "{s}", "covers": "{s} main", "read_at": null}}\\n' for s in sources)
        self.put('slots/findings', f'#!/bin/sh\n[ "$1" = sources ] && printf \'{rows}\'\n')
        (self.ws / 'slots/findings').chmod(0o755)

    def test_a_setup_that_fails_a_check_fails_the_health_check(self):
        self.put('findings/security.yaml', self.SETUP.replace('cap: 5', 'cap: 0'))
        self.put('findings/reports.yaml', self.SETUP)
        fails = self.check()[0]
        self.assertIn_any('findings/security.yaml: cap: is 0', fails)
        self.assertFalse(any('reports.yaml' in f for f in fails), fails)

    def test_each_source_the_slot_lists_and_a_setup_classes_nowhere_is_named_once(self):
        self.put('findings/security.yaml', self.SETUP)
        self.slot_lists('web-app', 'new-app', 'sandbox', 'other-app')
        fails, warns = self.check()
        self.assertEqual(fails, [])
        said = [w for w in warns if 'findings/security.yaml' in w]
        self.assertEqual(len(said), 1, warns)
        self.assertIn('classes 2 of', said[0])
        self.assertEqual((said[0].count('new-app'), said[0].count('other-app'), said[0].count('web-app')), (1, 1, 0))

    def test_a_slot_that_does_not_answer_counts_nothing_and_says_so(self):
        self.put('findings/security.yaml', self.SETUP)
        self.assertIn_any('so no unmapped source was counted', self.check()[1])


class TimeZone(Case):
    def zone(self, text):
        (self.ws / 'workspace.yaml').write_text((self.ws / 'workspace.yaml').read_text() + f'timezone: {text}\n')
        return self.check()[1]

    def test_a_placeholder_or_an_unknown_zone_warns_and_a_known_one_does_not(self):
        self.assertIn_any('timezone', self.zone('<IANA zone, e.g. Europe/Paris>'))

    def test_an_unknown_zone_warns(self):
        self.assertIn_any('Mars/Phobos', self.zone('Mars/Phobos'))

    def test_a_known_zone_is_clean(self):
        self.assertEqual(self.zone('Europe/Paris'), [])



class Unshared(Case):
    """A git workspace whose team branch never reached origin: the doctor says so, and names control-file commits the
    first push would let through unread."""

    def commit(self, message):
        testenv.sh(self.ws, 'git', 'add', '-A')
        testenv.sh(self.ws, 'git', 'commit', '-q', '-m', message)

    def test_a_workspace_with_no_origin_and_no_commits_stays_clean(self):
        self.assertEqual(self.check(), ([], []))

    def test_an_origin_without_the_team_branch_warns(self):
        self.commit('Founding setup')
        bare = Path(self.tmp.name) / 'team.git'
        testenv.sh(Path(self.tmp.name), 'git', 'init', '-q', '--bare', str(bare))
        testenv.sh(self.ws, 'git', 'remote', 'add', 'origin', str(bare))
        self.assertIn_any('origin has no main branch', self.check()[1])

    def test_an_unapproved_control_file_commit_is_named_before_the_first_share(self):
        self.commit('Founding setup')
        self.put('workspace.yaml', (self.ws / 'workspace.yaml').read_text() + 'modes:\n  - card\n')
        self.commit('Turn on a mode')
        self.assertIn_any('not shared yet, and the push will not catch it', self.check()[1])
        self.assertIn_any('workspace.yaml', self.check()[1])


class StalePaths(Case):
    """Records name files by full path: a moved workspace leaves them pointing at a folder that is gone."""

    def test_paths_under_a_moved_folder_are_grouped_by_the_folder_that_is_gone(self):
        home = Path(self.tmp.name) / 'home'
        (home / 'Projects' / 'new-name').mkdir(parents=True)
        old = home / 'Projects' / 'old-name'
        self.put('sessions/a/session.md', f'Read `{old}/slots/tracker` and {old}/runbooks/flows/x.md.\n')
        self.put('drafts/b.md', f'See {old}/sessions/a/session.md\n')
        self.put('sessions/c/session.md', f'Kept at {home}/Projects/new-name and in /usr/lib/x.\n')
        self.put('sessions/d/brief.md', f'Write {self.ws}/sessions/d/report.md when done.\n')
        said = doctor.check_stale_paths(self.ws, doctor.walk(self.ws)[0], home=home)
        self.assertEqual(len(said), 1, said)
        self.assertIn('2 record files', said[0])
        self.assertIn(str(old), said[0])

    def test_a_workspace_with_no_full_paths_is_clean(self):
        self.assertEqual(doctor.check_stale_paths(self.ws, doctor.walk(self.ws)[0], home=self.tmp.name), [])


if __name__ == '__main__':
    unittest.main()
