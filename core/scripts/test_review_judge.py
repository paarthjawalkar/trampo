#!/usr/bin/env python3
"""Judge a change to the reviewer before it lands: a held-out set frozen once, a replay only for a reviewer change and under
its cost cap, and a change kept only when it beats the noise of two runs on both judges."""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent  # noqa: E402
import approval  # noqa: E402
import common  # noqa: E402
import event  # noqa: E402
import review_agent  # noqa: E402
import review_judge  # noqa: E402
from test_agent import ReviewAgentWorld  # noqa: E402

NOW = 1_800_000_000


class Judged(ReviewAgentWorld):
    def change(self, n, labels=('fixed', 'rejected'), head=True, ref=None):
        ref = ref or f'repo#{n}'
        subject = review_agent.subject_of(ref)
        for k, label in enumerate(labels):
            more = {'review': ref, 'head': f'{n:07x}'} if head else {}
            args = dict(subject=subject, refs=[f'{subject}:F{k}'], category='correctness')
            event.write_finding(self.bot, f'{subject}-run', 'posted', **args, **more)
            if label:
                event.write_finding(self.bot, f'{subject}-run', label, **args)
        return ref


class Replays(Judged):
    def setUp(self):
        super().setUp()
        self.heads = ['abc1234', 'def5678', '0123abc', '4567def']
        rows = ''.join(f'| {ref} | {head} | F0 | correctness | fixed |\n' for ref, head in zip(self.changes * 2, self.heads))
        (self.bot / review_judge.HELDOUT).parent.mkdir(parents=True, exist_ok=True)
        (self.bot / review_judge.HELDOUT).write_text('| change | head | finding | category | label |\n| --- | --- | --- | --- | --- |\n' + rows)
        (self.bot / 'agents').mkdir(exist_ok=True)
        replay = self.bot / 'agents/replay-review.sh'
        replay.write_text('#!/bin/sh\n[ "$1" = -- ] && shift\nmkdir -p "$TRAMPO_REPLAYS"\n'
                          'echo "$1 $TRAMPO_REPLAY_HEAD" >> "$TRAMPO_REPLAYS/log"\n'
                          'echo "{\\"run\\": \\"$TRAMPO_REPLAY_RUN\\"}" > "$TRAMPO_REPLAYS/$TRAMPO_REPLAY_RUN-$1-$TRAMPO_REPLAY_HEAD.json"\n'
                          'echo "$TRAMPO_REPLAYS/$TRAMPO_REPLAY_RUN-$1-$TRAMPO_REPLAY_HEAD.json"\necho "session-$1"\n')
        replay.chmod(0o755)
        self.replays = Path(self.tmp.name) / 'replays'
        os.environ['TRAMPO_REPLAYS'] = str(self.replays)
        self.addCleanup(os.environ.pop, 'TRAMPO_REPLAYS')
        self.define()
        self.cap, self.price = 10.0, 1.0
        self.patch(mock.patch.object(approval, 'approved_config', lambda ws: {'replay_cost_cap': self.cap, 'prices': {'m': '1 1 1 1'}}
                                     if self.cap else {'prices': {'m': '1 1 1 1'}}))
        self.patch(mock.patch.object(review_judge, 'session_cost', lambda ws, session: self.price))

    def patch(self, p):
        p.start()
        self.addCleanup(p.stop)

    def define(self, extra=''):
        cfg = self.bot / 'agents/review-agent.yaml'
        keep = [l for l in cfg.read_text().splitlines() if not l.startswith(('replay', 'judges', '  - '))]
        cfg.write_text('\n'.join(keep) + '\nreplay: agents/replay-review.sh\n' + extra)

    def replay(self, current=False):
        return review_judge.replay(self.bot, 'review-agent', NOW, current)

    def refused(self, current=False):
        with self.assertRaises(SystemExit) as caught:
            self.replay(current)
        return str(caught.exception.code)

    def logged(self):
        return (self.replays / 'log').read_text().splitlines() if (self.replays / 'log').is_file() else []

    def records(self):
        return [e for e in common.load_events(self.bot)[0] if e.get('ev') == 'replay']

    def reviewer_changes(self, text='a new standard\n'):
        f = self.bot / 'memory/review/standards.md'
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f.read_text() + text if f.is_file() else text)

    def test_a_replay_is_refused_while_the_reviewer_has_not_changed_since_the_last_replay_and_runs_after_a_change(self):
        self.replay()
        self.assertEqual(len(self.logged()), 4)
        self.assertEqual(self.refused(), 'the reviewer has not changed since the last replay')
        self.assertEqual(len(self.logged()), 4)
        self.reviewer_changes()
        self.replay()
        self.assertEqual(len(self.logged()), 8)

    def test_a_replay_posts_nothing_to_the_code_host(self):
        before = [self.comments(r) for r in self.changes]
        self.replay()
        self.assertEqual([self.comments(r) for r in self.changes], before)

    def test_a_replay_stops_when_its_cost_reaches_the_cap_and_records_the_changes_it_replayed_and_what_it_spent(self):
        self.cap = 2.0
        self.replay()
        self.assertEqual(self.logged(), [f'{self.changes[0]} {self.heads[0]}', f'{self.changes[0]} {self.heads[2]}'])
        (rec,) = self.records()
        self.assertEqual(rec['refs'], [f'{self.changes[0]}@{self.heads[0]}', f'{self.changes[0]}@{self.heads[2]}'])
        self.assertEqual((rec['usage']['cost'], rec['usage']['cap'], rec['outcome']), (2.0, 2.0, 'parked'))
        self.assertIn('cost cap', rec['note'])

    def test_a_replay_that_ran_every_change_is_recorded_as_done_with_its_spend(self):
        self.replay()
        (rec,) = self.records()
        self.assertEqual((len(rec['refs']), rec['usage']['cost'], rec['outcome'], rec['fp']), (4, 4.0, 'done', review_judge.fingerprint(self.bot)))

    def test_a_replay_stopped_before_every_change_does_not_stand_as_the_last_replay(self):
        self.cap = 1.0
        self.replay()
        self.cap = 10.0
        self.replay()
        self.assertEqual(len(self.records()), 2)

    def test_a_replay_with_no_cap_is_refused_before_anything_runs(self):
        self.cap = None
        self.assertIn('replay_cost_cap', self.refused())
        self.assertEqual(self.logged(), [])
        self.assertEqual(self.records(), [])

    def test_a_replay_whose_cost_cannot_be_priced_stops_after_the_first_change_and_says_so(self):
        self.price = None
        self.replay()
        self.assertEqual(len(self.logged()), 1)
        (rec,) = self.records()
        self.assertEqual(rec['outcome'], 'parked')
        self.assertIn('priced', rec['note'])

    def test_a_third_current_run_at_one_fingerprint_is_refused_and_writes_no_replay_event(self):
        self.replay(current=True)
        self.replay(current=True)
        self.assertIn('already has its two current runs', self.refused(current=True))
        self.assertEqual(len(self.records()), 2)

    def test_no_replay_event_is_written_by_hand(self):
        with self.assertRaises(SystemExit) as caught:
            event.emit(self.bot, event.emit_args(sid='x-1', kind='review', ev='replay'))
        self.assertIn('never written by hand', str(caught.exception.code))


class Judging(Replays):
    def setUp(self):
        super().setUp()
        for letter in 'ab':
            f = self.bot / f'agents/judge-{letter}.sh'
            f.write_text('#!/bin/sh\n[ "$1" = -- ] && shift\n'
                         f'python3 -c \'import json,sys; print(json.load(open(sys.argv[2]))[json.load(open(sys.argv[1]))["run"]])\' "$1" "$SCORES_{letter.upper()}"\n')
            f.chmod(0o755)
            os.environ[f'SCORES_{letter.upper()}'] = str(Path(self.tmp.name) / f'scores-{letter}.json')
            self.addCleanup(os.environ.pop, f'SCORES_{letter.upper()}')
        self.define('judges:\n  - agents/judge-a.sh alpha\n  - agents/judge-b.sh beta\n')

    def runs(self):
        self.replay(current=True)
        self.replay(current=True)
        self.reviewer_changes()
        self.replay()
        return [e['subject'] for e in self.records()]

    def scores(self, ids, a, b):
        for letter, got in (('A', a), ('B', b)):
            Path(os.environ[f'SCORES_{letter}']).write_text(json.dumps(dict(zip(ids, got))))

    def judge(self, a, b):
        self.scores(self.runs(), a, b)
        return review_judge.judge(self.bot, 'review-agent', NOW)

    def test_the_change_is_kept_with_its_scores_when_it_is_above_both_current_runs_on_both_judges(self):
        said = self.judge((0.5, 0.6, 0.8), (0.4, 0.5, 0.7))
        self.assertEqual(said.splitlines()[0], 'keep')
        for score in ('0.8', '0.6', '0.5', '0.7', '0.4'):
            self.assertIn(score, said)
        (rec,) = [e for e in common.load_events(self.bot)[0] if e.get('ev') == 'judged']
        self.assertEqual(rec['verdict'], 'keep')

    def test_the_change_is_not_kept_when_it_is_above_the_current_runs_on_one_judge_only(self):
        said = self.judge((0.5, 0.6, 0.8), (0.4, 0.5, 0.45))
        self.assertEqual(said.splitlines()[0], 'do not keep')
        self.assertIn('0.45', said)

    def test_the_change_is_not_kept_when_it_is_within_the_current_runs(self):
        self.assertEqual(self.judge((0.5, 0.6, 0.55), (0.4, 0.5, 0.45)).splitlines()[0], 'do not keep')

    def test_the_change_is_not_kept_when_it_only_equals_the_better_current_run(self):
        self.assertEqual(self.judge((0.5, 0.6, 0.6), (0.4, 0.5, 0.7)).splitlines()[0], 'do not keep')

    def test_two_judges_of_two_families_are_not_warned_about(self):
        self.assertNotIn('only', self.judge((0.5, 0.6, 0.8), (0.4, 0.5, 0.7)))

    def test_two_judges_of_one_family_are_said_so_on_a_line_of_their_own(self):
        self.define('judges:\n  - agents/judge-a.sh alpha\n  - agents/judge-b.sh alpha\n')
        said = self.judge((0.5, 0.6, 0.8), (0.4, 0.5, 0.7)).splitlines()
        self.assertEqual(said[0], 'keep')
        self.assertIn('one model family only: alpha', said)

    def test_one_judge_is_said_so_on_a_line_of_its_own_and_decides_alone(self):
        self.define('judges:\n  - agents/judge-a.sh alpha\n')
        said = self.judge((0.5, 0.6, 0.8), (0, 0, 0)).splitlines()
        self.assertEqual(said[0], 'keep')
        self.assertIn('one judge only', said)

    def test_a_change_with_no_two_current_runs_or_with_the_reviewer_unchanged_is_not_judged(self):
        self.replay(current=True)
        self.reviewer_changes()
        self.replay()
        with self.assertRaises(SystemExit) as caught:
            review_judge.judge(self.bot, 'review-agent', NOW)
        self.assertIn('two runs of the current reviewer', str(caught.exception.code))

    def test_a_changed_run_at_the_same_fingerprint_as_the_two_current_runs_is_not_judged(self):
        self.replay()
        self.replay(current=True)
        self.replay(current=True)
        ids = [e['subject'] for e in self.records()]
        self.scores(ids, (0.5, 0.6, 0.8), (0.4, 0.5, 0.7))
        with self.assertRaises(SystemExit) as caught:
            review_judge.judge(self.bot, 'review-agent', NOW)
        self.assertIn('two runs of the current reviewer', str(caught.exception.code))
        self.assertEqual([e for e in common.load_events(self.bot)[0] if e.get('ev') == 'judged'], [])

    def test_a_findings_file_changed_after_its_replay_is_not_judged(self):
        ids = self.runs()
        self.scores(ids, (0.5, 0.6, 0.8), (0.4, 0.5, 0.7))
        next(self.replays.glob(f'{ids[0]}-*.json')).write_text('{}')
        with self.assertRaises(SystemExit) as caught:
            review_judge.judge(self.bot, 'review-agent', NOW)
        self.assertIn('changed since its replay', str(caught.exception.code))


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
        for env, verb in (({'TRAMPO_WORKER': '1'}, 'freeze'), ({'TRAMPO_AGENT': 'review-agent'}, 'freeze'),
                          ({'TRAMPO_WORKER': '1'}, 'replay'), ({'TRAMPO_AGENT': 'review-agent'}, 'judge')):
            code, _, said = self.verb(verb, 'review-agent', env=env)
            self.assertEqual(code, 2)
            self.assertFalse((self.bot / review_judge.HELDOUT).exists())
        code, said, _ = self.verb('freeze', 'review-agent')
        self.assertEqual(code, 0)
        self.assertIn(review_judge.HELDOUT, said)
        self.assertEqual(len(review_judge.heldout(self.bot)), 30)

    def test_the_agents_monitor_is_refused_the_verbs_too(self):
        (self.bot / 'agents/mon.yaml').write_text('kind: monitor\nwatches:\n  - review-agent\n')
        self.thirty()
        for verb in ('freeze', 'replay', 'judge'):
            code, _, said = self.verb(verb, 'review-agent', env={'TRAMPO_AGENT': 'mon'})
            self.assertEqual(code, 2, verb)
        self.assertFalse((self.bot / review_judge.HELDOUT).exists())

    def test_a_review_reference_that_would_not_read_back_stops_the_freeze_and_writes_nothing(self):
        for n in range(1, 31):
            if n == 3:
                self.change(n, ref='my repo#3')
            else:
                self.change(n)
        self.assertIn('would not read back', self.refused())
        self.assertFalse((self.bot / review_judge.HELDOUT).exists())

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
