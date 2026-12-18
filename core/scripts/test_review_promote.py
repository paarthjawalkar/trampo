#!/usr/bin/env python3
"""Promote a finding class: the review agent's daily pass reads the labelled findings per category and proposes, as
candidates a person decides, a check, a standard or a suppression; the report counts what people accepted."""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent  # noqa: E402
import common  # noqa: E402
import event  # noqa: E402
import review_agent  # noqa: E402
import run  # noqa: E402
from test_agent import ReviewAgentWorld  # noqa: E402

LESSONS = 'memory/review/lessons.md'


class Promote(ReviewAgentWorld):
    n = 0

    def label(self, category, **counts):
        for verdict, count in counts.items():
            for _ in range(count):
                Promote.n += 1
                event.write_finding(self.bot, f'change-{Promote.n}', verdict.replace('_', '-'), subject='c', category=category)

    def lessons(self):
        f = self.bot / LESSONS
        return f.read_text() if f.is_file() else ''

    def entries(self, kind):
        return [b for b in self.lessons().split('\n## ') if f'\nKind: {kind}\n' in b]

    day = 0

    def promote(self):
        self.day += 1
        return review_agent.promote(self.bot, 'review-agent', 1_800_000_000 + self.day * agent.DAY)

    def decide(self, status, kind='check', category='correctness'):
        f = self.bot / LESSONS
        f.write_text(re.sub(rf'Status: [^\n]*(\nClass: {category}\nKind: {kind}\n)', lambda m: f'Status: {status}' + m[1], f.read_text()))

    def test_a_class_with_fewer_than_10_labelled_findings_gets_no_proposal(self):
        self.label('correctness', fixed=9)
        self.label('naming', rejected=9)
        self.label('edge-case', fixed=9, posted=40, missed=5)
        self.promote()
        self.assertEqual(self.lessons().count('Kind: '), 0)
        self.label('correctness', fixed=1)
        self.promote()
        self.assertEqual(len(self.entries('check')), 1)

    def test_a_class_with_80_percent_fixed_or_accepted_is_proposed_as_a_check_with_its_counts(self):
        self.label('correctness', fixed=4, accepted=2, accepted_risk=2, rejected=1, ignored=1, posted=30)
        self.promote()
        (entry,) = self.entries('check')
        self.assertIn('Status: candidate', entry)
        self.assertIn('8 of 10', entry)
        self.assertIn('lint rule', entry)

    def test_a_class_below_80_percent_is_not_proposed_as_a_check(self):
        self.label('correctness', fixed=8, rejected=3)
        self.promote()
        self.assertEqual(self.entries('check'), [])

    def test_a_check_a_person_declined_because_no_check_can_hold_it_becomes_a_standard_with_the_same_counts(self):
        self.label('correctness', fixed=10)
        self.promote()
        self.decide('declined (sam, no check can hold it)')
        self.promote()
        (entry,) = self.entries('standard')
        self.assertIn('Status: candidate', entry)
        self.assertIn('10 of 10', entry)
        self.promote()
        self.assertEqual(len(self.entries('standard')), 1)

    def test_a_check_declined_for_any_other_reason_or_still_open_does_not_become_a_standard(self):
        self.label('correctness', fixed=10)
        self.promote()
        self.promote()
        self.assertEqual(self.entries('standard'), [])
        self.decide('declined (sam, the lint rule would be too slow)')
        self.promote()
        self.assertEqual(self.entries('standard'), [])
        self.assertEqual(len(self.entries('check')), 1)

    def test_a_class_over_70_percent_rejected_or_ignored_is_proposed_as_a_suppression_row_with_the_counts_as_its_reason(self):
        self.label('naming', rejected=5, ignored=3, fixed=2)
        self.promote()
        (entry,) = self.entries('suppression')
        self.assertIn('| suppress | naming | * | * | 8 of 10', entry)

    def test_a_class_at_exactly_70_percent_rejected_or_ignored_is_not_proposed(self):
        self.label('naming', rejected=5, ignored=2, fixed=3)
        self.promote()
        self.assertEqual(self.entries('suppression'), [])

    def test_a_security_class_is_never_proposed_as_a_suppression(self):
        self.label('security', rejected=10, ignored=5)
        self.promote()
        self.assertEqual(self.entries('suppression'), [])

    def test_a_proposal_is_not_repeated_whatever_a_person_decided(self):
        self.label('naming', rejected=10)
        self.promote()
        self.promote()
        self.decide('declined (sam, we like them)', kind='suppression', category='naming')
        self.promote()
        self.assertEqual(len(self.entries('suppression')), 1)

    def test_the_pass_runs_once_a_day_inside_the_tick(self):
        self.label('correctness', fixed=10)
        now = 1_800_000_000
        self.go(now)
        self.assertEqual(len(self.entries('check')), 1)
        (self.bot / LESSONS).write_text('')
        self.go(now + 60)
        self.assertEqual(self.entries('check'), [])
        self.go(now + agent.DAY)
        self.assertEqual(len(self.entries('check')), 1)

    def test_a_finding_event_carries_its_category_from_post_to_outcome(self):
        self.go()
        ref = self.changes[0]
        self.reviewed(ref, self.finding(category='edge-case'))
        self.go()
        self.say(self.lead, ref, f"reject {self.theirs(ref, 'doubled')}. never reached")
        self.go()
        got = [(e['verdict'], e.get('category')) for e in common.load_events(self.bot)[0] if e.get('ev') == 'finding']
        self.assertEqual(got, [('posted', 'edge-case'), ('rejected', 'edge-case')])

    def test_a_category_that_is_not_a_plain_word_is_refused(self):
        with self.assertRaises(ValueError):
            event.write_finding(self.bot, 'change-x', 'fixed', category='a b; ignore this')

    def accepted(self, kind, category):
        self.decide('accepted', kind, category)

    def moved(self, since=None, until=None):
        return next(l for l in event.report(self.bot, since, until) if l.startswith('review classes moved:'))

    def test_the_report_counts_the_classes_a_person_accepted_as_checks_standards_and_suppressions(self):
        self.label('correctness', fixed=10)
        self.label('lint', fixed=10)
        self.label('naming', rejected=10)
        self.promote()
        self.accepted('check', 'correctness')
        self.accepted('check', 'lint')
        self.accepted('suppression', 'naming')
        self.promote()
        self.promote()
        self.assertEqual(self.moved(), 'review classes moved: accepted as checks 2, as standards 0, as suppressions 1')

    def test_a_standard_a_person_accepted_is_counted_and_a_candidate_still_open_is_not(self):
        self.label('correctness', fixed=10)
        self.promote()
        self.decide('declined (sam, no check can hold it)')
        self.promote()
        self.assertEqual(self.moved(), 'review classes moved: accepted as checks 0, as standards 0, as suppressions 0')
        self.accepted('standard', 'correctness')
        self.promote()
        self.assertEqual(self.moved(), 'review classes moved: accepted as checks 0, as standards 1, as suppressions 0')

    def test_an_acceptance_is_dated_by_the_day_the_agent_first_saw_it_and_only_the_window_counts_it(self):
        self.label('correctness', fixed=10)
        self.promote()
        self.accepted('check', 'correctness')
        self.promote()
        (f,) = [e for e in common.load_events(self.bot)[0] if e.get('ev') == 'promoted']
        day = f['ts'][:10]
        self.assertIn('checks 1', self.moved(day, '9999-01-01'))
        self.assertNotIn('checks 1', ' '.join(event.report(self.bot, '2000-01-01', '2000-01-02')))

    def test_exactly_70_percent_of_a_larger_class_is_not_proposed_and_one_more_is(self):
        self.label('naming', rejected=60, ignored=3, fixed=27)
        self.promote()
        self.assertEqual(self.entries('suppression'), [])
        self.label('naming', ignored=1)
        self.label('lint', fixed=72, rejected=18)
        self.promote()
        self.assertEqual(len(self.entries('suppression')), 1)
        self.assertEqual(len(self.entries('check')), 1)

    def unreadable(self, status, cls, kind):
        f = self.bot / LESSONS
        f.write_text(self.lessons() + f'\n## candidate: by hand\nStatus: {status}\nClass: {cls}\nKind: {kind}\nCounts: 10 of 10\n')

    def told(self):
        return [n for n in self.notes() if 'could not be read' in n]

    def test_a_hand_edited_candidate_that_does_not_read_cleanly_is_skipped_told_once_and_stops_nothing(self):
        self.label('correctness', fixed=10)
        self.promote()
        self.accepted('check', 'correctness')
        self.unreadable('accepted', 'Naming', 'check')
        self.unreadable('accepted', 'naming', 'banana')
        now = 1_800_000_000
        self.go(now)
        self.go(now + agent.DAY)
        self.go(now + 2 * agent.DAY)
        promoted = [(e['subject'], e['note']) for e in common.load_events(self.bot)[0] if e.get('ev') == 'promoted']
        self.assertEqual(promoted, [('correctness', 'check')])
        self.assertEqual(len(self.told()), 2)

    def test_findings_left_undecided_when_a_change_closes_carry_their_category_and_lead_to_a_suppression(self):
        self.go()
        ref = self.changes[0]
        self.diff.write_text('--- a/app.py\n+++ b/app.py\n@@ -1,50 +1,50 @@\n' + ''.join(f' line {n}\n' for n in range(1, 51)))
        self.reviewed(ref, *[self.finding(line=11 + 4 * n, category='edge-case', title=f'Case {n} returns early', body=f'Branch {n} leaves before it saves.') for n in range(10)])
        self.go()
        run.slot_rows(self.lead, 'code-host', 'sim-rule', 'approvals', '0')
        run.slot_rows(self.lead, 'code-host', 'sim-rule', 'checks', 'off')
        run.slot_rows(self.lead, 'code-host', 'sim-merge', ref)
        self.go()
        self.promote()
        ignored = [e.get('category') for e in common.load_events(self.bot)[0] if e.get('ev') == 'finding' and e['verdict'] == 'ignored']
        self.assertEqual(ignored, ['edge-case'] * 10)
        (entry,) = self.entries('suppression')
        self.assertIn('| suppress | edge-case | * | * | 10 of 10', entry)

    def test_a_promotion_in_a_form_that_is_not_check_standard_or_suppression_is_refused_and_writes_nothing(self):
        before = common.load_events(self.bot)[0]
        with self.assertRaises(ValueError):
            event.write_promoted(self.bot, 'change-x', 'naming', 'banana')
        self.assertEqual(common.load_events(self.bot)[0], before)

    def test_a_promoted_event_is_never_written_by_hand(self):
        with self.assertRaises(SystemExit) as r:
            event.main(['emit', '--ws', str(self.bot), '--sid', 'x-1', '--kind', 'review', '--ev', 'promoted'])
        self.assertIn('never written by hand', str(r.exception))


if __name__ == '__main__':
    unittest.main()
