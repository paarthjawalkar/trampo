#!/usr/bin/env python3
"""The runtime's list of background sessions, driven by a stand-in `claude` that prints a list shaped like the runtime's and
never starts a session: a worker waiting on a prompt, a blocked one, a restart that has to resume or replace its workers."""
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402
import agent  # noqa: E402
import claims  # noqa: E402
import run  # noqa: E402
import runtime  # noqa: E402
from test_agent import World  # noqa: E402

def full(n):
    return f'{n:08x}-0000-4000-8000-0000000000a1'


class StandIn(World):
    """A `claude` first on PATH: `agents --json` prints list.json, `logs ID` prints log-ID, `stop ID` is written down."""

    def setUp(self):
        super().setUp()
        self.fake = Path(self.tmp.name) / 'fake'
        (self.fake / 'bin').mkdir(parents=True)
        (self.fake / 'list.json').write_text('[]')
        script = self.fake / 'bin' / 'claude'
        script.write_text(f'#!/bin/sh\nd={self.fake}\necho "$1 $2" >> $d/calls\ncase "$1" in\n'
                          f'  agents) [ -f $d/unreadable ] && exit 1; cat $d/list.json ;;\n'
                          f'  logs) cat "$d/log-$2" ;;\n  stop) echo "$2" >> $d/stopped ;;\n  *) exit 1 ;;\nesac\n')
        script.chmod(0o755)
        patch = mock.patch.dict(os.environ, {'PATH': f'{self.fake / "bin"}:{os.environ["PATH"]}'})
        patch.start()
        self.addCleanup(patch.stop)
        self.top = Path(self.tmp.name)
        (self.bot / 'agents/card-agent.yaml').write_text('kind: card\nassignee: Tin Agent\ncap: 1\ninterval: 15\nlaunch: agents/launch.sh\n')
        (self.bot / 'agents/launch.sh').write_text(
            f'#!/bin/sh\n[ "$1" = -- ] && shift\necho "$1 resume=${{TRAMPO_RESUME:-}} said=${{TRAMPO_INTERRUPTED:-}}" >> {self.top}/launched\n'
            f'[ -n "${{TRAMPO_RESUME:-}}" ] && [ -f {self.top}/resume-fails ] && exit 1\n'
            f'cat {self.top}/prints 2>/dev/null || echo "Background session aaaaaaaa started"\n')

    def listing(self, *rows):
        (self.fake / 'list.json').write_text(json.dumps([
            {'id': r[0][:8], 'sessionId': r[0], 'name': r[1], 'state': r[2], 'kind': 'background', 'cwd': '/x', 'startedAt': 1}
            for r in rows]))

    def say(self, session, text):
        (self.fake / f'log-{session}').write_text(text)

    def calls(self):
        f = self.fake / 'calls'
        return f.read_text().splitlines() if f.exists() else []

    def stopped(self):
        f = self.fake / 'stopped'
        return f.read_text().split() if f.exists() else []

    def blockers(self):
        import records
        f = records.folder(self.bot, 'card-agent') / 'blockers.md'
        return f.read_text() if f.exists() else ''

    def ledger(self):
        return [e for e in __import__('common').load_events(self.bot)[0] if e.get('ev') == 'block']

    def start_one(self):
        (self.top / 'prints').write_text(f'Background session {full(1)[:8]} started\n')
        self.assertEqual(self.tick(), 'launched')
        item = self.items[0]
        return item


class Adapter(StandIn):
    def test_the_list_gives_each_session_its_id_name_and_state(self):
        self.listing((full(1), 'worker-a', 'busy'), (full(2), 'worker-b', 'waiting'))
        rows, why = runtime.sessions()
        self.assertEqual([(r['session'], r['name'], r['state']) for r in rows],
                         [(full(1), 'worker-a', 'busy'), (full(2), 'worker-b', 'waiting')])
        self.assertEqual(why, '')

    def test_a_list_that_cannot_be_read_is_none_with_a_reason_and_not_an_empty_list(self):
        (self.fake / 'unreadable').write_text('')
        rows, why = runtime.sessions()
        self.assertIsNone(rows)
        self.assertIn('failed', why)
        (self.fake / 'unreadable').unlink()
        (self.fake / 'list.json').write_text('not json')
        self.assertIsNone(runtime.sessions()[0])
        (self.fake / 'list.json').write_text('{"a": 1}')
        self.assertIsNone(runtime.sessions()[0])

    def test_a_runtime_other_than_claude_says_it_has_no_list(self):
        rows, why = runtime.sessions('other')
        self.assertIsNone(rows)
        self.assertIn('no list of background sessions', why)
        self.assertEqual(self.calls(), [])

    def test_a_recorded_id_names_one_session_by_full_id_short_id_or_prefix_and_never_by_a_guess(self):
        self.listing((full(1), 'a', 'busy'), (full(2), 'b', 'busy'), ('0000000f-0000-4000-8000-0000000000a1', 'c', 'busy'),
                     ('0000000f-0000-4000-8000-0000000000a2', 'd', 'busy'))
        rows = runtime.sessions()[0]
        self.assertEqual(runtime.find(rows, full(1))['name'], 'a')
        self.assertEqual(runtime.find(rows, full(2)[:8])['name'], 'b')
        self.assertIsNone(runtime.find(rows, '0000000f'))
        self.assertIsNone(runtime.find(rows, 'gone'))


class Waiting(StandIn):
    def test_a_worker_waiting_on_a_prompt_is_stopped_and_its_item_parked_with_the_question_in_one_step(self):
        item = self.start_one()
        self.listing((full(1), 'worker', 'waiting'))
        self.say(full(1), 'working\nDo you want to delete the staging database? (y/n)\n')
        launched = self.sent()
        word, notes = agent.tick(self.bot, 'card-agent')
        self.assertEqual(self.stopped(), [full(1)])
        self.assertLess(self.calls().index(f'logs {full(1)}'), self.calls().index(f'stop {full(1)}'))
        self.assertNotIn(item, agent.load(self.bot, 'card-agent', 'pool'))
        self.assertIn(item, agent.load(self.bot, 'card-agent', 'waits'))
        text = self.blockers()
        self.assertIn('Do you want to delete the staging database? (y/n)', text)
        self.assertIn('cause=prompt', text)
        line = [e for e in self.ledger() if e.get('cause') == 'prompt']
        self.assertEqual(len(line), 1)
        self.assertIn('Do you want to delete the staging database', line[0]['ask'])
        self.assertTrue(any('brief' in n and item in n for n in notes), notes)
        agent.tick(self.bot, 'card-agent')
        self.assertEqual([i for i in self.sent() if i == item], [item])
        self.assertEqual(launched.count(item), 1)

    def test_a_blocked_worker_is_not_parked_and_its_last_turn_is_read_first(self):
        item = self.start_one()
        self.listing((full(1), 'worker', 'blocked'))
        self.say(full(1), 'the rate limit resets in 10 minutes\n')
        word, notes = agent.tick(self.bot, 'card-agent')
        self.assertIn(f'logs {full(1)}', self.calls())
        self.assertEqual(self.stopped(), [])
        self.assertEqual(self.ledger(), [])
        self.assertIn(item, agent.load(self.bot, 'card-agent', 'pool'))
        self.assertTrue(any('blocked' in n and 'rate limit resets' in n for n in notes), notes)

    def test_a_list_that_cannot_be_read_parks_and_stops_nothing_and_says_so(self):
        item = self.start_one()
        self.listing((full(1), 'worker', 'waiting'))
        (self.fake / 'unreadable').write_text('')
        word, notes = agent.tick(self.bot, 'card-agent')
        self.assertEqual(self.stopped(), [])
        self.assertIn(item, agent.load(self.bot, 'card-agent', 'pool'))
        self.assertEqual(self.ledger(), [])
        self.assertTrue(any('session list' in n and 'not read' in n for n in notes), notes)

    def test_a_runtime_other_than_claude_leaves_every_worker_alone_and_says_it_has_no_list(self):
        item = self.start_one()
        cfg = self.bot / 'workspace.yaml'
        cfg.write_text(cfg.read_text() + 'run:\n  runtime: other\n')
        word, notes = agent.tick(self.bot, 'card-agent')
        self.assertIn(item, agent.load(self.bot, 'card-agent', 'pool'))
        self.assertTrue(any('no list of background sessions' in n for n in notes), notes)


class Recorded(StandIn):
    def pool(self):
        cfg = self.bot / 'workspace.yaml'
        cfg.write_text(cfg.read_text() + 'run:\n  pool: 3\n  items: 3\n')

    def test_a_workers_claim_records_its_full_session_id_after_the_start(self):
        self.pool()
        self.listing((full(1), 'worker', 'busy'))
        item = self.start_one()
        mine = [r for _, r in claims.shared(self.bot) if r.get('kind') == 'worker' and r.get('item') == item]
        self.assertEqual([r.get('session') for r in mine], [full(1)])

    def test_the_session_is_kept_as_printed_when_the_list_cannot_name_it(self):
        self.pool()
        (self.fake / 'unreadable').write_text('')
        item = self.start_one()
        mine = [r for _, r in claims.shared(self.bot) if r.get('item') == item and r.get('kind') == 'worker']
        self.assertEqual([r.get('session') for r in mine], [full(1)[:8]])


class RecoveryWorld(StandIn):
    def pool(self):
        cfg = self.bot / 'workspace.yaml'
        cfg.write_text(cfg.read_text() + 'run:\n  pool: 3\n  items: 3\n')

    def setUp(self):
        super().setUp()
        self.pool()
        self.a, self.b, self.c = self.items
        for item in self.items:
            claims.take(self.bot, 'worker', f'item:{item}', item, 'agent card-agent')

    def recover(self, controller='c1', now=None):
        return agent.recover(self.bot, 'card-agent', controller, now or time.time())


class Recovery(RecoveryWorld):
    def test_each_worker_claim_is_sorted_into_resume_finished_live_or_unknown(self):
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({self.a: agent.stamp(time.time()), self.b: agent.stamp(time.time()),
                                                                 self.c: agent.stamp(time.time())}))
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({self.a: {'session': full(1)}, self.b: {'session': full(2)}}))
        claims.update(self.bot, 'worker', f'item:{self.a}', self.a, session=full(1))
        claims.update(self.bot, 'worker', f'item:{self.b}', self.b, session=full(2))
        self.listing((full(1), 'a', 'busy'), (full(2), 'b', 'done'))
        outcome = agent.recovery_plan(self.bot, 'card-agent')
        self.assertEqual({k: v[0] for k, v in outcome.items()}, {self.a: 'live', self.b: 'finished', self.c: 'unknown'})
        self.listing((full(1), 'a', 'stopped'), (full(2), 'b', 'busy'))
        self.assertEqual(agent.recovery_plan(self.bot, 'card-agent')[self.a][0], 'resume')
        self.listing()
        self.assertEqual(agent.recovery_plan(self.bot, 'card-agent')[self.a][0], 'resume')

    def test_every_live_state_is_sorted_live_so_recovery_never_starts_a_second_session(self):
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({self.a: agent.stamp(time.time())}))
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({self.a: {'session': full(1)}}))
        claims.update(self.bot, 'worker', f'item:{self.a}', self.a, session=full(1))
        for state in ('busy', 'idle', 'waiting', 'blocked'):
            self.listing((full(1), 'a', state))
            self.assertEqual(agent.recovery_plan(self.bot, 'card-agent')[self.a][0], 'live', state)

    def test_an_unreadable_list_makes_recovery_refuse_and_change_nothing(self):
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({self.a: {'session': full(1)}}))
        (self.fake / 'unreadable').write_text('')
        before = (self.sent(), agent.load(self.bot, 'card-agent', 'pool'), agent.load(self.bot, 'card-agent', 'sessions'))
        word, notes = self.recover()
        self.assertEqual(word, 'refused')
        self.assertTrue(any('session list' in n and 'not read' in n for n in notes), notes)
        self.assertEqual((self.sent(), agent.load(self.bot, 'card-agent', 'pool'), agent.load(self.bot, 'card-agent', 'sessions')), before)
        self.assertEqual(self.stopped(), [])
        (self.fake / 'unreadable').unlink()
        self.listing((full(1), 'a', 'stopped'))
        self.assertEqual(self.recover()[0], 'recovered')

    def test_a_resume_records_the_new_id_and_stops_the_session_it_replaced(self):
        item = self.a
        claims.update(self.bot, 'worker', f'item:{item}', item, session=full(1))
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({item: {'session': full(1)}}))
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({item: agent.stamp(time.time())}))
        self.say(full(1), 'running the unit tests for the export route\n')
        self.listing((full(1), 'a', 'stopped'))
        (self.top / 'prints').write_text(f'Background session {full(9)[:8]} started\n')
        real = runtime.sessions
        seen = []

        def listed(rt='claude'):
            seen.append(1)
            if len(seen) > 1:
                self.listing((full(1), 'a', 'idle'), (full(9), 'a-again', 'busy'))
            return real(rt)
        with mock.patch.object(runtime, 'sessions', listed):
            word, notes = self.recover()
        self.assertEqual(word, 'recovered')
        last = self.launched.read_text().splitlines()[-1]
        self.assertIn(f'{item} resume={full(1)} said=interrupted: running the unit tests for the export route', last)
        self.assertEqual(self.stopped(), [full(1)])
        mine = [r for _, r in claims.shared(self.bot) if r.get('kind') == 'worker' and r.get('item') == item]
        self.assertEqual([r.get('session') for r in mine], [full(9)])
        self.assertEqual(agent.load(self.bot, 'card-agent', 'sessions')[item]['session'], full(9))

    def test_a_resume_stops_a_replaced_session_that_is_waiting_on_a_prompt(self):
        item = self.a
        claims.update(self.bot, 'worker', f'item:{item}', item, session=full(1))
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({item: {'session': full(1)}}))
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({item: agent.stamp(time.time())}))
        self.say(full(1), 'running the unit tests for the export route\n')
        self.listing((full(1), 'a', 'stopped'))
        (self.top / 'prints').write_text(f'Background session {full(9)[:8]} started\n')
        real = runtime.sessions
        seen = []

        def listed(rt='claude'):
            seen.append(1)
            if len(seen) > 1:
                self.listing((full(1), 'a', 'waiting'), (full(9), 'a-again', 'busy'))
            return real(rt)
        with mock.patch.object(runtime, 'sessions', listed):
            word, notes = self.recover()
        self.assertEqual(word, 'recovered')
        self.assertEqual(self.stopped(), [full(1)])


class Recovery2(RecoveryWorld):
    def test_a_resume_that_keeps_the_same_session_id_is_not_stopped(self):
        item = self.a
        claims.update(self.bot, 'worker', f'item:{item}', item, session=full(1))
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({item: {'session': full(1)}}))
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({item: agent.stamp(time.time())}))
        self.listing((full(1), 'a', 'stopped'))
        (self.top / 'prints').write_text(f'Background session {full(1)[:8]} started\n')
        real = runtime.sessions
        seen = []

        def listed(rt='claude'):
            seen.append(1)
            if len(seen) > 1:
                self.listing((full(1), 'a', 'busy'))
            return real(rt)
        with mock.patch.object(runtime, 'sessions', listed):
            self.recover()
        self.assertEqual(self.stopped(), [])

    def test_a_failed_resume_starts_a_new_worker_from_the_items_records_and_records_its_id(self):
        item = self.a
        claims.update(self.bot, 'worker', f'item:{item}', item, session=full(1))
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({item: {'session': full(1)}}))
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({item: agent.stamp(time.time())}))
        self.listing((full(1), 'a', 'stopped'))
        (self.top / 'resume-fails').write_text('')
        (self.top / 'prints').write_text(f'Background session {full(7)[:8]} started\n')
        real = runtime.sessions
        seen = []

        def listed(rt='claude'):
            seen.append(1)
            if len(seen) > 1:
                self.listing((full(1), 'a', 'stopped'), (full(7), 'fresh', 'busy'))
            return real(rt)
        with mock.patch.object(runtime, 'sessions', listed):
            word, notes = self.recover()
        tail = self.sent()
        self.assertTrue(any(l.startswith(f'{item} resume={full(1)}') for l in self.launched.read_text().splitlines()))
        self.assertTrue(self.launched.read_text().splitlines()[-1].startswith(f'{item} resume= said='))
        mine = [r for _, r in claims.shared(self.bot) if r.get('kind') == 'worker' and r.get('item') == item]
        self.assertEqual([r.get('session') for r in mine], [full(7)])
        self.assertTrue(any('new worker' in n and item in n for n in notes), notes)

    def test_recovery_runs_once_per_controller_start(self):
        item = self.a
        agent.mark(self.bot, 'card-agent', 'sessions', json.dumps({item: {'session': full(1)}}))
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({item: agent.stamp(time.time())}))
        self.listing((full(1), 'a', 'busy'))
        self.assertEqual(self.recover('c1')[0], 'recovered')
        self.assertEqual(self.recover('c1')[0], 'already-recovered')
        self.assertEqual(self.recover('c2')[0], 'recovered')

    def test_an_unknown_claim_is_judged_from_the_items_records(self):
        done, open_ = self.a, self.b
        (self.bot / 'sessions' / done).mkdir(parents=True, exist_ok=True)
        (self.bot / 'sessions' / done / 'report.md').write_text('Commit: abc1234\n')
        agent.mark(self.bot, 'card-agent', 'pool', json.dumps({done: agent.stamp(time.time()), open_: agent.stamp(time.time())}))
        self.listing()
        plan = agent.recovery_plan(self.bot, 'card-agent')
        self.assertEqual((plan[done][0], plan[open_][0]), ('unknown', 'unknown'))
        self.assertEqual((plan[done][1], plan[open_][1]), ('finished', 'new'))


class Alive(StandIn):
    def setUp(self):
        super().setUp()
        (self.watch / 'agents/agents-monitor.yaml').write_text('kind: monitor\nwatches:\n  - card-agent\nstuck_hours: 8\n')

    def found(self):
        return [t for _, t, _ in agent.findings(self.watch, 'agents-monitor', time.time())]

    def test_a_listed_running_session_named_for_the_agent_is_alive_without_a_beat(self):
        self.listing((full(5), 'card-agent', 'busy'))
        self.assertFalse(any('no tick within' in t for t in self.found()))

    def test_a_waiting_or_blocked_or_idle_session_is_alive_without_a_beat(self):
        for state in ('idle', 'waiting', 'blocked'):
            self.listing((full(5), 'card-agent', state))
            self.assertFalse(any('no tick within' in t for t in self.found()), state)

    def test_a_session_that_has_ended_or_is_not_listed_falls_back_to_the_beat_test(self):
        self.listing((full(5), 'card-agent', 'stopped'))
        self.assertTrue(any('no tick within' in t for t in self.found()))
        self.listing()
        self.assertTrue(any('no tick within' in t for t in self.found()))
        (self.fake / 'unreadable').write_text('')
        self.assertTrue(any('no tick within' in t for t in self.found()))
        agent.mark(self.watch, 'card-agent', 'beat', 'now')
        self.assertFalse(any('no tick within' in t for t in self.found()))


if __name__ == '__main__':
    unittest.main()
