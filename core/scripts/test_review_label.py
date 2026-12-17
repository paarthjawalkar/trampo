#!/usr/bin/env python3
"""Label and measure: a finding's outcome from what a later head did to its lines and what a person said, and the
reviewer's precision read against the spread of the windows before it."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402
import event  # noqa: E402
import testenv  # noqa: E402
from test_agent import ReviewAgentWorld  # noqa: E402


class Labels(ReviewAgentWorld):
    def setUp(self):
        super().setUp()
        cfg = self.bot / 'agents/review-agent.yaml'
        cfg.write_text(cfg.read_text().replace('cap: 1', 'cap: 2'))

    def outcomes(self):
        return [(e['verdict'], e.get('refs'), e.get('note')) for e in common.load_events(self.bot)[0]
                if e.get('ev') == 'finding' and e['verdict'] not in ('posted',)]

    def later_head(self, ref, edit=None):
        self.new_head(ref)
        self.go()
        if edit:
            (self.tree / 'app.py').write_text(''.join(f'{edit.get(n, f"line {n}")}\n' for n in range(1, 61)))
        self.go()

    def test_a_finding_whose_line_a_later_head_changed_is_fixed_and_one_whose_lines_did_not_change_keeps_its_label(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding(), self.finding(line=12, category='edge-case', title='The retry has no limit'))
        self.go()
        self.later_head(ref, {11: 'line eleven, rewritten'})
        found = self.outcomes()
        self.assertEqual([v for v, _, _ in found], ['fixed'])
        self.assertTrue(found[0][1][0].endswith(self.theirs(ref, 'doubled')))

    def test_a_finding_a_person_already_decided_is_not_relabelled_fixed(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding())
        self.say(self.lead, ref, f"reject {self.theirs(ref, 'doubled')}. never reached")
        self.go()
        self.later_head(ref, {11: 'line eleven, rewritten'})
        self.assertEqual([v for v, _, _ in self.outcomes()], ['rejected'])

    def test_an_accept_risk_reply_with_a_reason_is_accepted_risk_and_one_without_a_reason_is_not(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding(), self.finding(line=12, category='edge-case', title='The retry has no limit'))
        self.go()
        self.say(self.lead, ref, f"accept risk {self.theirs(ref, 'doubled')}: refunds are capped upstream")
        self.say(self.lead, ref, f"accept risk {self.theirs(ref, 'no limit')}")
        self.go()
        self.go()
        self.assertEqual([v for v, _, _ in self.outcomes()], ['accepted-risk'])

    def test_a_finding_first_posted_at_a_later_head_on_lines_unchanged_since_the_earlier_head_is_a_miss(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding(line=20, title='The date is read twice'))
        first = self.commits(ref)[1]
        self.go()
        self.later_head(ref)
        self.reviewed(ref, self.finding())
        self.go()
        self.assertEqual([(v, n) for v, _, n in self.outcomes()], [('missed', first)])

    def test_a_finding_on_lines_the_later_head_changed_is_not_a_miss(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding(line=20, title='The date is read twice'))
        self.go()
        self.later_head(ref, {11: 'line eleven, rewritten'})
        self.reviewed(ref, self.finding(evidence_quote='line eleven, rewritten'))
        self.go()
        self.assertEqual(self.outcomes(), [])

    def two_lines(self, second='line 12'):
        return self.finding(end_line=12, evidence_quote=f'line 11\n{second}')

    def test_a_two_line_finding_unchanged_at_a_later_head_stays_posted(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.two_lines())
        self.go()
        self.later_head(ref, {30: 'line thirty, rewritten'})
        self.assertEqual(self.outcomes(), [])

    def test_a_two_line_finding_with_one_line_edited_at_a_later_head_is_fixed(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.two_lines())
        self.go()
        self.later_head(ref, {12: 'line twelve, rewritten'})
        self.assertEqual([v for v, _, _ in self.outcomes()], ['fixed'])

    def test_a_two_line_finding_first_posted_at_a_later_head_on_unchanged_lines_is_a_miss(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding(line=20, title='The date is read twice'))
        first = self.commits(ref)[1]
        self.go()
        self.later_head(ref)
        self.reviewed(ref, self.two_lines())
        self.go()
        self.assertEqual([(v, n) for v, _, n in self.outcomes()], [('missed', first)])

    def test_a_two_line_finding_first_posted_at_a_later_head_on_changed_lines_is_not_a_miss(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding(line=20, title='The date is read twice'))
        self.go()
        self.later_head(ref, {12: 'line twelve, rewritten'})
        self.reviewed(ref, self.two_lines('line twelve, rewritten'))
        self.go()
        self.assertEqual(self.outcomes(), [])


class Precision(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = testenv.workspace(Path(self.tmp.name) / 'ws')
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def day(self, day, **counts):
        for verdict, count in counts.items():
            for _ in range(count):
                self.n += 1
                common.append(self.ws, f's{self.n}', {'kind': 'review', 'ev': 'finding', 'verdict': verdict.replace('_', '-')},
                              ts=f'{day}T10:00:00Z')

    def line(self):
        return next(l for l in event.report(self.ws, '2026-12-15', '2026-12-22') if l.startswith('review findings:'))

    def test_the_line_gives_the_windows_precision_and_the_lowest_and_highest_of_the_four_windows_before_it(self):
        self.day('2026-12-16', fixed=10, accepted=5, accepted_risk=3, rejected=7, ignored=4, missed=2)
        self.day('2026-12-10', fixed=12, rejected=8)
        self.day('2026-12-03', fixed=18, rejected=2)
        self.day('2026-11-26', fixed=10, rejected=10)
        self.day('2026-11-19', fixed=2, rejected=3)
        line = self.line()
        self.assertIn('precision 72% (18 of 25,', line)
        self.assertIn('lowest 50% and highest 90%', line)
        self.assertIn('ignored 4', line)
        self.assertIn('missed 2', line)

    def test_a_window_with_fewer_than_20_findings_of_known_outcome_is_too_few_to_read(self):
        self.day('2026-12-16', fixed=10, rejected=9, ignored=30)
        self.assertIn('precision: too few to read (19)', self.line())

    def test_a_window_before_with_fewer_than_20_is_left_out_of_the_band(self):
        self.day('2026-12-16', fixed=15, rejected=5)
        self.day('2026-12-10', fixed=1, rejected=9)
        self.day('2026-12-03', fixed=16, rejected=4)
        self.assertIn('lowest 80% and highest 80%', self.line())


if __name__ == '__main__':
    unittest.main()
