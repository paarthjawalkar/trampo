#!/usr/bin/env python3
"""The review measure: of the items that reached Ready for release in a window, the rounds after the first push, read
from the runs' phase logs, and the important findings that got past the self review, read from memory/review/findings.md."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402
import common  # noqa: E402
import event  # noqa: E402

SEED = HERE.parent / 'seeds' / 'memory' / 'review' / 'findings.md'
TO_RELEASE = ['Coding', 'Local checks', 'Review request', 'Waiting review', 'Ready', 'Owner review', 'Ready for release']


class Line(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = testenv.workspace(Path(self.tmp.name) / 'ws')
        common.append(self.ws, 's1', {'kind': 'run', 'ev': 'start', 'subject': 'sprint'}, ts='2026-12-01T00:00:00Z')
        self.logs = {}

    def tearDown(self):
        self.tmp.cleanup()

    def moves(self, item, phases, day='2026-12-01', run='sprint', start=0):
        """One phase-log line per phase, a minute apart, in the shape run.py writes."""
        log = self.logs.setdefault(run, [])
        was = 'Open'
        for n, to in enumerate(phases):
            log.append((f'{day}T{(start + n) // 60:02d}:{(start + n) % 60:02d}Z', item, was, to))
            was = to
        folder = self.ws / 'sessions' / run
        folder.mkdir(parents=True, exist_ok=True)
        items = sorted({i for _, i, _, _ in log})
        (folder / 'run-ledger.md').write_text(f'# Run ledger: {run}\n\n| item | title | needs | worker | branch | review | next |\n'
                                              '| --- | --- | --- | --- | --- | --- | --- |\n'
                                              + ''.join(f'| {i} | t |  | w | b | r#1 | n |\n' for i in items))
        (folder / 'phase-log.md').write_text(f'# Phase log: {run}\n\n' + ''.join(
            f'{at} {i} {w} -> {t}  {"review: a finding" if t == "Coding" and w != "Open" else "on"}\n' for at, i, w, t in log))

    def findings(self, *rows):
        """Rows under the seed's own header, each a {column: value}."""
        text = SEED.read_text()
        header = next(l for l in text.splitlines() if l.startswith('| ') and 'Class' in l)
        columns = [c.strip() for c in header.strip().strip('|').split('|')]
        f = self.ws / 'memory' / 'review' / 'findings.md'
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text + ''.join('| ' + ' | '.join(r.get(c, '') for c in columns) + ' |\n' for r in rows))

    def line(self, since=None, until=None):
        return next((l for l in event.report(self.ws, since, until) if l.startswith('review:')), None)

    def test_a_window_with_no_item_at_ready_for_release_says_so(self):
        self.moves('alpha', ['Coding', 'Review request', 'Waiting review'])
        self.assertEqual(self.line(), 'review: none in this window')

    def test_an_item_pushed_once_and_released_had_no_round_after_the_first_push(self):
        self.moves('alpha', TO_RELEASE)
        self.assertEqual(self.line(), 'review: items 1, rounds after the first push median 0, most 0, '
                                      'important findings past the self review 0')

    def test_each_return_to_coding_after_the_push_is_a_round_and_an_even_count_takes_the_middle_two(self):
        back = ['Coding', 'Review request', 'Waiting review', 'Triaging findings']
        self.moves('alpha', TO_RELEASE)
        self.moves('beta', back + TO_RELEASE, start=100)
        self.moves('gamma', back * 2 + TO_RELEASE, start=200)
        self.moves('delta', back * 3 + TO_RELEASE, start=300)
        self.assertEqual(self.line(), 'review: items 4, rounds after the first push median 1.5, most 3, '
                                      'important findings past the self review 0')

    def test_an_item_sent_back_after_ready_for_release_counts_its_rounds_up_to_its_last_arrival_there(self):
        self.moves('alpha', TO_RELEASE + ['Open'] + TO_RELEASE)
        self.assertIn('items 1, rounds after the first push median 1, most 1,', self.line())

    def test_an_item_sent_back_to_open_and_pushed_again_had_a_round_and_a_parked_one_did_not(self):
        self.moves('alpha', ['Coding', 'Review request', 'Waiting review', 'Open'] + TO_RELEASE)
        self.moves('beta', ['Coding', 'Review request', 'Waiting review', 'parked', 'Waiting review', 'Ready', 'Owner review',
                            'Ready for release'], start=100)
        self.assertIn('rounds after the first push median 0.5, most 1,', self.line())

    def test_an_abandoned_item_is_not_counted(self):
        self.moves('alpha', TO_RELEASE)
        self.moves('beta', ['Coding', 'Review request', 'Waiting review', 'Abandoned'], start=100)
        self.assertIn('review: items 1,', self.line())

    def test_the_same_item_in_two_runs_counts_once_with_the_rounds_of_both(self):
        self.moves('alpha', ['Coding', 'Review request', 'Waiting review', 'Abandoned'], run='first')
        self.moves('alpha', TO_RELEASE, run='second', start=100)
        self.assertIn('review: items 1, rounds after the first push median 1, most 1,', self.line())

    def test_an_item_counts_in_the_window_where_it_reached_ready_for_release_with_its_rounds_before_the_window(self):
        self.moves('alpha', ['Coding', 'Review request', 'Waiting review', 'Coding'], day='2026-11-30')
        self.moves('alpha', ['Review request'] + TO_RELEASE[3:], day='2026-12-02')
        self.moves('beta', TO_RELEASE, day='2026-11-30', start=100)
        self.moves('gamma', TO_RELEASE, day='2026-12-04', start=200)
        self.assertEqual(self.line(since='2026-12-01', until='2026-12-03'),
                         'review: items 1, rounds after the first push median 1, most 1, important findings past the self review 0')

    def test_a_round_after_ready_for_release_in_the_window_is_not_counted_against_it(self):
        self.moves('alpha', TO_RELEASE + ['Coding', 'Review request'], day='2026-12-02')
        self.assertIn('median 0, most 0,', self.line(since='2026-12-02'))

    def test_escapes_are_the_important_findings_the_self_review_missed_on_the_windows_items_by_class(self):
        self.moves('alpha', TO_RELEASE)
        self.moves('beta', TO_RELEASE, start=100)
        self.findings(
            {'Item': 'alpha', 'Class': 'error-handling', 'Severity': 'MAJOR', 'Caught by the self review': 'no', 'Source': 'reviewer'},
            {'Item': 'beta', 'Class': 'error-handling', 'Severity': 'BLOCKER', 'Caught by the self review': 'No', 'Source': 'owner'},
            {'Item': 'beta', 'Class': 'std-02', 'Severity': 'BLOCKER', 'Caught by the self review': 'no', 'Source': 'reviewer'},
            {'Item': 'alpha', 'Class': 'std-03', 'Severity': 'BLOCKER', 'Caught by the self review': 'yes', 'Source': 'self review'},
            {'Item': 'alpha', 'Class': 'naming', 'Severity': 'MINOR', 'Caught by the self review': 'no', 'Source': 'reviewer'},
            {'Item': 'outside', 'Class': 'std-02', 'Severity': 'BLOCKER', 'Caught by the self review': 'no', 'Source': 'reviewer'})
        self.assertTrue(self.line().endswith('important findings past the self review 3 (error-handling 2, std-02 1)'), self.line())

    def test_an_escape_with_no_known_severity_counts_as_important_and_is_said(self):
        self.moves('alpha', TO_RELEASE)
        self.findings({'Item': 'alpha', 'Class': 'tests', 'Caught by the self review': 'no', 'Source': 'reviewer'})
        self.assertTrue(self.line().endswith(
            'important findings past the self review 1 (tests 1; 1 with no known severity, counted as important)'), self.line())

    def test_a_phase_log_a_worker_could_write_in_its_items_folder_is_not_read(self):
        self.moves('alpha', TO_RELEASE)
        self.moves('ghost', TO_RELEASE, run='alpha', start=100)
        self.assertIn('review: items 1,', self.line())

    def test_a_folder_that_holds_a_ledger_and_is_named_as_an_item_is_left_out_and_said(self):
        self.moves('alpha', TO_RELEASE)
        self.moves('sprint', TO_RELEASE, run='alpha', start=100)
        line = self.line()
        self.assertEqual(line.split(';')[0], 'review: none in this window')
        self.assertIn('2 phase logs left out', line)

    def test_a_ledger_planted_in_an_item_folder_is_one_folder_left_out_and_the_run_is_counted(self):
        self.moves('alpha', TO_RELEASE)
        self.moves('ghost', TO_RELEASE, run='alpha', start=100)
        self.assertIn('review: items 1,', self.line())
        self.assertIn('1 phase logs left out', self.line())

    def test_a_phase_log_or_ledger_that_is_a_link_is_not_read(self):
        self.moves('alpha', TO_RELEASE, run='sprint')
        for name in ('phase-log.md', 'run-ledger.md'):
            outside = Path(self.tmp.name) / f'outside-{name}'
            real = self.ws / 'sessions' / 'sprint' / name
            outside.write_text(real.read_text())
            real.unlink()
            real.symlink_to(outside)
        self.assertEqual(self.line(), 'review: none in this window')

    def test_a_ledger_that_is_a_link_names_nothing_so_it_makes_no_conflict(self):
        self.moves('alpha', TO_RELEASE)
        self.moves('ghost', ['Coding'], run='planted')
        ledger = self.ws / 'sessions' / 'planted' / 'run-ledger.md'
        outside = Path(self.tmp.name) / 'outside-ledger.md'
        outside.write_text(ledger.read_text().replace('ghost', 'sprint'))
        ledger.unlink()
        ledger.symlink_to(outside)
        self.assertNotIn('left out', self.line())

    def test_the_seed_names_the_columns_the_measure_reads(self):
        header = next(l for l in SEED.read_text().splitlines() if l.startswith('| ') and 'Class' in l)
        for column in ('Item', 'Class', 'Severity', 'Caught by the self review', 'Source'):
            self.assertIn(f'| {column} |', header)

    def test_the_card_mode_and_the_run_brief_ask_for_each_findings_severity(self):
        modules = HERE.parent.parent / 'modules'
        for rel in ('mode-card/seeds/modes/card.md', 'mode-run/templates/brief.md'):
            self.assertIn('its class, its severity', ' '.join((modules / rel).read_text().split()), rel)


if __name__ == '__main__':
    unittest.main()
