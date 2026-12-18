#!/usr/bin/env python3
"""Judge a change to the reviewer before it lands: a held-out set frozen once, a replay only for a reviewer change and under
its cost cap, and a change kept only when it beats the noise of two runs on both judges."""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent  # noqa: E402
import event  # noqa: E402
import review_agent  # noqa: E402
import review_judge  # noqa: E402
from test_agent import ReviewAgentWorld  # noqa: E402

NOW = 1_800_000_000


class Judged(ReviewAgentWorld):
    def change(self, n, labels=('fixed', 'rejected'), head=True):
        ref = f'repo#{n}'
        subject = review_agent.subject_of(ref)
        for k, label in enumerate(labels):
            more = {'review': ref, 'head': f'{n:07x}'} if head else {}
            args = dict(subject=subject, refs=[f'{subject}:F{k}'], category='correctness')
            event.write_finding(self.bot, f'{subject}-run', 'posted', **args, **more)
            if label:
                event.write_finding(self.bot, f'{subject}-run', label, **args)
        return ref


class Frozen(Judged):
    def verb(self, *words, env=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env or {}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = agent.main(['--ws', str(self.bot), *words])
        return code, out.getvalue(), err.getvalue()

    def freeze(self):
        return review_judge.freeze(self.bot, 'review-agent', NOW)

    def refused(self):
        with self.assertRaises(SystemExit) as caught:
            self.freeze()
        return str(caught.exception.code)

    def thirty(self, extra=0):
        for n in range(1, 31 + extra):
            self.change(n)

    def test_a_posted_finding_carries_its_review_and_head(self):
        self.go()
        self.reviewed(self.changes[0], self.finding())
        self.go()
        posted = [e for e in review_agent.load_events(self.bot)[0] if e.get('ev') == 'finding' and e.get('verdict') == 'posted']
        self.assertEqual([(e['review'], bool(e['head'])) for e in posted], [(self.changes[0], True)])

    def test_the_first_30_changes_whose_findings_all_have_a_label_are_listed_with_their_heads_and_labels(self):
        self.change(4, labels=('fixed', None))
        self.change(7, head=False)
        for n in [n for n in range(1, 34) if n not in (4, 7)]:
            self.change(n)
        self.freeze()
        want = [n for n in range(1, 34) if n not in (4, 7)][:30]
        held = review_judge.heldout(self.bot)
        self.assertEqual(list(held), [f'repo#{n}' for n in want])
        text = (self.bot / review_judge.HELDOUT).read_text()
        self.assertIn('| repo#3 | 0000003 | F0 | correctness | fixed |', text)
        self.assertIn('| repo#3 | 0000003 | F1 | correctness | rejected |', text)
        self.assertEqual(held['repo#3'], ['0000003'])

    def test_a_second_freeze_is_refused_and_changes_nothing(self):
        self.thirty(extra=1)
        self.freeze()
        before = (self.bot / review_judge.HELDOUT).read_text()
        self.change(40)
        self.assertIn('already frozen', self.refused())
        self.assertEqual((self.bot / review_judge.HELDOUT).read_text(), before)

    def test_fewer_than_30_such_changes_is_refused_saying_how_many(self):
        for n in range(1, 30):
            self.change(n)
        self.change(30, labels=('fixed', None))
        self.assertIn('only 29', self.refused())
        self.assertFalse((self.bot / review_judge.HELDOUT).exists())

    def test_the_freeze_verb_freezes_for_a_person_and_a_worker_or_an_agent_is_refused(self):
        self.thirty()
        for env in ({'TRAMPO_WORKER': '1'}, {'TRAMPO_AGENT': 'review-agent'}):
            code, _, said = self.verb('freeze', 'review-agent', env=env)
            self.assertEqual(code, 2)
            self.assertFalse((self.bot / review_judge.HELDOUT).exists())
        code, said, _ = self.verb('freeze', 'review-agent')
        self.assertEqual(code, 0)
        self.assertIn(review_judge.HELDOUT, said)
        self.assertEqual(len(review_judge.heldout(self.bot)), 30)

    def test_a_held_out_change_is_not_counted_when_promoting_a_class(self):
        for n in range(1, 31):
            self.change(n, labels=('rejected',))
        for n in range(31, 35):
            self.change(n, labels=('rejected',))
        self.freeze()
        review_agent.promote(self.bot, 'review-agent', NOW)
        self.assertNotIn('Kind: suppression', (self.bot / 'memory/review/lessons.md').read_text() if (self.bot / 'memory/review/lessons.md').is_file() else '')
        for n in range(35, 41):
            self.change(n, labels=('rejected',))
        review_agent.promote(self.bot, 'review-agent', NOW + 2 * agent.DAY)
        self.assertIn('10 of 10', (self.bot / 'memory/review/lessons.md').read_text())

    def test_a_held_out_change_gives_no_candidate_lesson(self):
        self.thirty()
        self.freeze()
        rec = {'subject': review_agent.subject_of('repo#3'), 'sid': 'repo-3-run'}
        self.assertIsNone(review_agent.lesson(self.bot, rec, {'id': 'F0', 'text': 'x'}, 'wrong', NOW))
        other = {'subject': 'repo-99', 'sid': 'repo-99-run'}
        self.assertIsNotNone(review_agent.lesson(self.bot, other, {'id': 'F0', 'text': 'x'}, 'wrong', NOW))


if __name__ == '__main__':
    unittest.main()
