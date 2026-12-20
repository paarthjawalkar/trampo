#!/usr/bin/env python3
"""The secret-read check: a call whose text would print a credential is refused before it runs. It reads the text of the
call, never what it prints, so it narrows the commonest leaks and is no sandbox."""
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402
import common  # noqa: E402
import hooks  # noqa: E402

REFUSED = (
    ('Bash', {'command': 'cat .env'}),
    ('Bash', {'command': 'cat .ENV'}),
    ('Bash', {'command': "python3 -c \"print(open('.Env').read())\""}),
    ('Bash', {'command': 'cat app/.env.local'}),
    ('Bash', {'command': 'grep PORT .env.production'}),
    ('Bash', {'command': "python3 -c \"print(open('.env').read())\""}),
    ('Bash', {'command': 'cat ~/.claude/settings.json'}),
    ('Bash', {'command': 'head .claude/settings.local.json'}),
    ('Bash', {'command': 'cat sessions/run/workers/W-1.settings.json'}),
    ('Bash', {'command': 'env'}),
    ('Bash', {'command': 'printenv'}),
    ('Bash', {'command': 'env | grep -i proxy'}),
    ('Bash', {'command': 'set'}),
    ('Bash', {'command': 'export -p'}),
    ('Bash', {'command': 'echo $GITHUB_TOKEN'}),
    ('Bash', {'command': 'echo "key: ${Api_Key}"'}),
    ('Bash', {'command': 'printf %s "$DB_PASSWORD"'}),
    ('Bash', {'command': 'printenv CLIENT_SECRET'}),
    ('Bash', {'command': 'echo $deploy_private_key'}),
    ('Bash', {'command': 'echo $CLOUD_CREDENTIALS'}),
    ('Read', {'file_path': 'WS/.env'}),
    ('Read', {'file_path': '~/.claude/settings.json'}),
    ('Read', {'file_path': '~/.Claude/Settings.json'}),
    ('Read', {'file_path': 'WS/.Env.local'}),
    ('read', {'path': '.env.staging'}),
    ('Grep', {'pattern': 'PORT', 'path': 'WS/.env', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'glob': '.env*', 'output_mode': 'content'}),
    ('grep', {'pattern': 'x', 'path': '.env'}),
)
PASSED = (
    ('Bash', {'command': '[ -n "$GITHUB_TOKEN" ] && echo set'}),
    ('Bash', {'command': 'test -z "$API_KEY" || echo present'}),
    ('Bash', {'command': 'cat .env.example'}),
    ('Bash', {'command': 'cat .ENV.Example'}),
    ('Bash', {'command': 'cp .env.sample .env'}),
    ('Bash', {'command': 'grep -rn token core/'}),
    ('Bash', {'command': 'cat .env | python3 -B MASK'}),
    ('Bash', {'command': 'env | python3 MASK'}),
    ('Bash', {'command': 'echo "$TOKEN" | python3 -B MASK'}),
    ('Bash', {'command': 'cat .env | wc -l'}),
    ('Bash', {'command': 'cat .env | grep -c PORT'}),
    ('Bash', {'command': "jq '.model' ~/.claude/settings.json"}),
    ('Bash', {'command': "grep '^PORT=' .env"}),
    ('Bash', {'command': 'grep -c TOKEN .env'}),
    ('Bash', {'command': 'env NODE_ENV=test npm test'}),
    ('Bash', {'command': 'set -euo pipefail'}),
    ('Bash', {'command': 'export PATH=$PATH:/x'}),
    ('Bash', {'command': 'echo .env >> .gitignore'}),
    ('Bash', {'command': 'curl -H "Authorization: Bearer $API_TOKEN" https://example.invalid'}),
    ('Bash', {'command': 'ls -la .envrc .env'}),
    ('Bash', {'command': 'sed -i.bak s/a/b/ .env.local'}),
    ('Bash', {'command': 'tee sessions/run/workers/W-1.settings.json < mine.json'}),
    ('Bash', {'command': 'claude -p "go" --settings sessions/run/workers/W-1.settings.json'}),
    ('Read', {'file_path': 'WS/.env.example'}),
    ('Read', {'file_path': 'WS/core/settings.json'}),
    ('Grep', {'pattern': 'token', 'path': 'WS/core'}),
    ('Grep', {'pattern': 'PORT', 'path': 'WS/.env'}),
    ('Grep', {'pattern': 'x', 'path': 'WS', 'glob': '*.py', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'path': 'WS', 'glob': '!.env*', 'output_mode': 'content'}),
)
# what an automated review found getting past the first version, each refused now
BYPASSES = (
    ('Bash', {'command': 'cat .env | grep -e -c'}),
    ('Bash', {'command': 'cat .env | grep x -- -c'}),
    ('Bash', {'command': 'cat .env | grep -ec'}),
    ('Bash', {'command': 'cat .env | echo mask.py'}),
    ('Bash', {'command': 'cat .env | python3 /tmp/mask.py'}),
    ('Bash', {'command': 'cat .env | python3 -c "import sys; print(sys.stdin.read())" MASK'}),
    ('Bash', {'command': 'test -n "$(cat .env)" && echo set'}),
    ('Bash', {'command': 'echo "$(<.env)"'}),
    ('Bash', {'command': 'ls `cat .env`'}),
    ('Bash', {'command': 'ls <(cat ~/.claude/settings.json)'}),
    ('Bash', {'command': 'git add $(cat .env.local)'}),
    ('Bash', {'command': 'grep ^PORT= -e . .env'}),
    ('Bash', {'command': 'grep ^PORT= --regexp=. .env'}),
    ('Bash', {'command': 'grep ^PORT= -f all.txt .env'}),
    ('Bash', {'command': 'grep ^PORT= . .env'}),
    ('Bash', {'command': "jq '.model' --from-file all.jq ~/.claude/settings.json"}),
    ('Bash', {'command': "jq -f all.jq '.model' ~/.claude/settings.json"}),
    ('Grep', {'pattern': 'x', 'glob': '*', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'glob': '.en?', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'glob': '{a.py,.env}', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'path': 'WS', 'output_mode': 'content'}),
    ('grep', {'pattern': 'x', 'path': 'WS'}),
)
NESTED = (
    ('Bash', {'command': 'cat .env | sed s/a/b/ | grep PORT'}),
    ('Bash', {'command': 'cat .env | head -5 | tr a-z A-Z | tail -2'}),
    ('Bash', {'command': 'cat .env | python3 -B MASK | cat | head -1 && cat .env | head'}),
    ('Bash', {'command': 'bash -c "cat .env | head -2"'}),
    ('Bash', {'command': 'sh -c "env | sort | head"'}),
    ('Bash', {'command': 'echo "$(cat .env | head -1)"'}),
    ('Bash', {'command': 'echo $(echo $(cat .env))'}),
    ('Bash', {'command': 'env | sort | head'}),
    ('Bash', {'command': '(cat .env | head -2)'}),
    ('Bash', {'command': '{ cat .env; } | head -2'}),
)
NESTED_PASSED = (
    ('Bash', {'command': 'cat .env | head -3 | python3 -B MASK'}),
    ('Bash', {'command': 'env | sort | python3 -B MASK'}),
    ('Bash', {'command': 'cat .env | sed s/a/b/ | wc -l'}),
    ('Bash', {'command': 'cat .env | sort | grep -c PORT'}),
)
SEARCH_CONTENT = (
    ('Grep', {'pattern': 'TOKEN=.*', 'path': 'WS/.env', 'output_mode': 'content'}),
    ('Grep', {'pattern': '.*', 'path': 'WS/.env', 'output_mode': 'content', '-n': True}),
    ('Grep', {'pattern': 'x', 'path': 'WS/.env.local', 'output_mode': 'content', '-A': 3}),
    ('Grep', {'pattern': 'x', 'glob': '**/.env', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'glob': '.env.*', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'path': 'WS/.claude', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'path': 'WS/.claude/settings.local.json', 'output_mode': 'content'}),
    ('Grep', {'pattern': '"env"', 'glob': 'settings*.json', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'glob': '.env', 'output_mode': 'content', 'multiline': True}),
    ('Grep', {'pattern': 'x', 'type': 'json', 'path': 'WS/.claude', 'output_mode': 'content'}),
)
SEARCH_PASSED = (
    ('Grep', {'pattern': 'TOKEN=.*', 'path': 'WS/.env', 'output_mode': 'files_with_matches'}),
    ('Grep', {'pattern': 'TOKEN', 'path': 'WS/.env', 'output_mode': 'count'}),
    ('Grep', {'pattern': 'TOKEN=.*', 'path': 'WS/core', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'path': 'WS/.env.example', 'output_mode': 'content'}),
    ('Grep', {'pattern': 'x', 'glob': '*.md', 'path': 'WS/docs', 'output_mode': 'content'}),
)
BACKGROUND = (
    ('Bash', {'command': 'cat .env &'}),
    ('Bash', {'command': 'cat .env & echo started'}),
    ('Bash', {'command': 'sleep 1 & cat .env'}),
    ('Bash', {'command': 'echo $API_TOKEN & wait'}),
    ('Bash', {'command': 'env & wait'}),
    ('Bash', {'command': 'cat .env | python3 -B MASK & cat .env'}),
    ('Bash', {'command': 'true & printenv'}),
)
BACKGROUND_PASSED = (
    ('Bash', {'command': 'sleep 1 & echo started'}),
    ('Bash', {'command': 'cat .env | python3 -B MASK & wait'}),
    ('Bash', {'command': 'npm test & npm run lint & wait'}),
)
SEVERAL = (
    ('Bash', {'command': 'echo $API_TOKEN $DB_PASSWORD'}),
    ('Bash', {'command': 'cat .env ~/.claude/settings.json'}),
    ('Bash', {'command': 'cat .env.example; cat .env'}),
    ('Bash', {'command': 'cat .env | python3 -B MASK; cat ~/.claude/settings.json'}),
    ('Bash', {'command': 'cat .env | python3 -B MASK; echo $DB_PASSWORD'}),
    ('Bash', {'command': '[ -n "$API_TOKEN" ] && echo $DB_PASSWORD'}),
    ('Bash', {'command': 'printenv API_TOKEN DB_PASSWORD'}),
    ('Bash', {'command': 'head .env .env.local .env.production'}),
    ('Bash', {'command': 'echo $API_TOKEN; env'}),
)
SEVERAL_PASSED = (
    ('Bash', {'command': 'cat .env .env.local | python3 -B MASK'}),
    ('Bash', {'command': 'cat .env | python3 -B MASK; cat .env.local | python3 -B MASK'}),
    ('Bash', {'command': 'echo "$API_TOKEN" | python3 -B MASK; echo "$DB_PASSWORD" | python3 -B MASK'}),
    ('Bash', {'command': '[ -n "$API_TOKEN" ] && [ -n "$DB_PASSWORD" ] && echo both'}),
    ('Bash', {'command': 'cat .env.example .env.sample'}),
)


# an indexed jq key path reads one named key, as a plain key path does (issue #92)
INDEXED_KEY_NOT_READ = (
    "jq -r '.a[0]' w1.settings.json",
    "jq -rc .a.b w1.settings.json",
    "jq --raw-output .a w1.settings.json",
    "jq '.sandbox.filesystem.allowWrite[-1]' w1.settings.json",
    "jq '.sandbox.filesystem.allowWrite[0]' w1.settings.json",
    "jq '.a[0][1]' w1.settings.json",
    "jq '.a.b[2].c' w1.settings.json",
)
# still refused: a secret key, or a filter that is not a key path
INDEXED_KEY_READ = (
    "jq -L .a[0] . w1.settings.json",
    "jq --arg .a[0] v . w1.settings.json",
    "jq -L .a[0] '$__loc__' .env",
    "jq -L .a . w1.settings.json",
    "jq --arg .a v . w1.settings.json",
    "jq -L .a '$__loc__' .env",
    "jq -rL .a . w1.settings.json",
    "jq --argjson .a 1 . w1.settings.json",
    "jq --rawfile .a x . w1.settings.json",
    "jq --slurpfile .a x . w1.settings.json",
    "jq --indent .a . w1.settings.json",
    "jq --args .a . w1.settings.json",
    "jq --jsonargs .a . w1.settings.json",
    "jq --someday .a . w1.settings.json",
    "jq '.apiKeys[0]' w1.settings.json",
    "jq '.env[0]' w1.settings.json",
    "jq '.headers[0]' w1.settings.json",
    "jq '.a[0].token' w1.settings.json",
    "jq '.[0]' w1.settings.json",
    "jq '.a[]' w1.settings.json",
    "jq '.a[0:2]' w1.settings.json",
    "jq '.a[\"token\"]' w1.settings.json",
    "jq '.a[0] | .token' w1.settings.json",
)
# a grep or rg that reads a secret file its text does not name, or that rg -L made look quiet
SEARCH_REACHES_SECRET = (
    "grep -R PORT .",
    "grep --dereference-recursive PORT .",
    "grep -d recurse PORT .",
    "grep -drecurse PORT .",
    "grep -n -d recurse PORT",
    "grep --directories=recurse PORT .",
    "grep --directories recurse PORT .",
    "grep -R PORT ldir",
    "rg -u -u PORT cfg",
    "rg -u -n -u PORT cfg",
    "rg --unrestricted --unrestricted PORT cfg",
    "rg -u --unrestricted PORT cfg",
    "rg -L PORT .env",
    "rg -L '.env' docs",
    "grep -n e e",
    "grep PORT notes",
    "grep -r PORT cfglink",
    "grep -r PORT .",
    "grep -rn PORT",
    "rg --hidden PORT",
    "rg --hidden PORT cfg",
    "rg -uu PORT cfg",
    "rg -. PORT cfg",
    "grep -r -e PORT .",
)
# searches that reach no secret file and name none: let through, as on main
SEARCH_REACHES_NONE = (
    "grep -r PORT ldir",
    "grep -d skip PORT docs",
    "rg -u PORT cfg",
    "rg --unrestricted PORT cfg",
    "grep -rn PORT \"$PWD\"",
    "grep -n PORT docs/a.md",
    "grep -rn PORT docs",
    "rg PORT docs",
    "rg PORT cfg",
    "rg -u PORT cfg",
    "rg PORT",
    "grep -rn PORT $HOME/nothere",
    "grep -n PORT gone",
)


QUOTED_BUILTINS = (
    ('Bash', {'command': 'echo \'{"a": 1,\n"set"\n}\' > x.json'}),
    ('Bash', {'command': 'printf \'["a",\n"export -p"]\' > x.json'}),
    ('Bash', {'command': 'echo \'{"a": 1;\n"env"\n}\' > x.json'}),
    ('Bash', {'command': 'curl -d \'{"k": 1}\n  "printenv"\' https://example.invalid'}),
    ('Bash', {'command': 'git commit -m \'a; set\''}),
    ('Bash', {'command': 'echo \'{"set": 1}\''}),
)
BUILTINS_AT_A_COMMAND = (
    ('Bash', {'command': 'set'}),
    ('Bash', {'command': 'echo a; set'}),
    ('Bash', {'command': 'true && set | head'}),
    ('Bash', {'command': 'echo \'{"a": 1}\'\n"set"'}),
    ('Bash', {'command': 'echo "a" ; \'env\''}),
)


class SecretRead(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = testenv.workspace(Path(self.tmp.name) / 'ws')
        self.log = common.state_dir(self.ws) / 'hook-log.jsonl'

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, tool, given):
        given = {k: v.replace('WS', str(self.ws)).replace('MASK', str(HERE / 'mask.py')) if isinstance(v, str) else v
                 for k, v in given.items()}
        return hooks.gate_why({'tool_name': tool, 'tool_input': given, 'cwd': str(self.ws), 'session_id': 'c1'})

    def rows(self):
        return [json.loads(l) for l in self.log.read_text().splitlines() if '"secret-read"' in l] if self.log.exists() else []

    def mode(self, value):
        (self.ws / 'workspace.yaml').write_text((self.ws / 'workspace.yaml').read_text() + f'hooks:\n  secret-read: {value}\n')

    def test_a_call_that_would_print_a_secret_is_refused_with_one_line_naming_the_way_around(self):
        for tool, given in REFUSED:
            why = self.call(tool, given)
            self.assertTrue(why, given)
            self.assertNotIn('\n', why)
            self.assertIn('mask.py', why, given)

    def test_what_got_past_the_first_version_is_refused(self):
        (self.ws / '.env').write_text('PORT=1\n')
        for tool, given in BYPASSES:
            self.assertTrue(self.call(tool, given), given)

    def test_nested_filters_search_content_patterns_background_and_several_secrets(self):
        (self.ws / '.env').write_text('PORT=1\n')
        (self.ws / '.env.example').write_text('PORT=\n')
        (self.ws / 'core').mkdir(exist_ok=True)
        (self.ws / 'docs').mkdir(exist_ok=True)
        for group in (NESTED, SEARCH_CONTENT, BACKGROUND, SEVERAL):
            for tool, given in group:
                with self.subTest(given):
                    self.assertTrue(self.call(tool, given))
        for group in (NESTED_PASSED, SEARCH_PASSED, BACKGROUND_PASSED, SEVERAL_PASSED):
            for tool, given in group:
                with self.subTest(given):
                    self.assertIsNone(self.call(tool, given))

    def test_a_builtin_that_prints_every_variable_is_matched_where_a_command_starts_and_not_inside_quotes(self):
        for tool, given in BUILTINS_AT_A_COMMAND:
            with self.subTest(given):
                self.assertTrue(self.call(tool, given))
        for tool, given in QUOTED_BUILTINS:
            with self.subTest(given):
                self.assertIsNone(self.call(tool, given))

    def test_a_recursive_search_past_the_walk_limit_is_judged_by_what_the_walk_saw(self):
        for n in range(4):
            (self.ws / 'docs' / f'd{n}').mkdir(parents=True)
            (self.ws / 'seen' / f'd{n}').mkdir(parents=True)
        (self.ws / 'seen' / '.env').write_text('K=1\n')
        with mock.patch.object(hooks, 'WALK_LIMIT', 2):
            self.assertIsNone(self.call('Bash', {'command': 'grep -rn PORT docs'}))
            self.assertTrue(self.call('Bash', {'command': 'grep -rn PORT seen'}))
            self.assertTrue(self.call('Grep', {'pattern': 'PORT', 'path': 'WS/docs', 'output_mode': 'content'}))

    def test_an_indexed_jq_key_is_read_like_a_plain_one(self):
        for cmd in INDEXED_KEY_NOT_READ:
            with self.subTest(cmd):
                self.assertIsNone(self.call('Bash', {'command': cmd}))
        for cmd in INDEXED_KEY_READ:
            with self.subTest(cmd):
                self.assertTrue(self.call('Bash', {'command': cmd}))

    def test_a_search_that_reaches_a_secret_file_through_a_link_or_a_walk_is_refused(self):
        (self.ws / '.env').write_text('PORT=1\n')
        (self.ws / 'docs').mkdir(exist_ok=True)
        (self.ws / 'docs' / 'a.md').write_text('x\n')
        (self.ws / 'cfg').mkdir(exist_ok=True)
        (self.ws / 'cfg' / '.env').write_text('K=1\n')
        (self.ws / 'notes').symlink_to(self.ws / '.env')
        (self.ws / 'cfglink').symlink_to(self.ws / 'cfg')
        (self.ws / 'e').symlink_to(self.ws / '.env')
        (self.ws / 'ldir').mkdir()
        (self.ws / 'ldir' / 'sub').symlink_to(self.ws / 'cfg')
        for cmd in SEARCH_REACHES_SECRET:
            with self.subTest(cmd):
                self.assertTrue(self.call('Bash', {'command': cmd}))
        for cmd in SEARCH_REACHES_NONE:
            with self.subTest(cmd):
                self.assertIsNone(self.call('Bash', {'command': cmd}))

    def test_ordinary_work_runs(self):
        (self.ws / '.env').write_text('PORT=1\n')
        for tool, given in PASSED:
            self.assertIsNone(self.call(tool, given), given)
        self.assertEqual(self.rows(), [])

    def test_a_search_glob_is_matched_against_env_names_only(self):
        (self.ws / '.claude').mkdir(exist_ok=True)
        (self.ws / '.claude' / 'settings.json').write_text('{}')
        (self.ws / 'sub').mkdir()
        (self.ws / 'sub' / '.env.prod').write_text('PORT=1\n')
        for glob in ('*.json', '**/*.json', '*settings*'):
            for path in ({'path': 'WS'}, {}):
                self.assertIsNone(self.call('Grep', {'pattern': 'x', 'glob': glob, 'output_mode': 'content', **path}), glob)
        for glob in ('.env*', '*.env', '{.env,a}', '*.prod', 'sub/*'):
            self.assertTrue(self.call('Grep', {'pattern': 'x', 'path': 'WS', 'glob': glob, 'output_mode': 'content'}), glob)
        self.assertTrue(self.call('Read', {'file_path': 'WS/.claude/settings.json'}))
        self.assertTrue(self.call('Bash', {'command': 'cat .claude/settings.json'}))

    def test_a_search_glob_that_names_a_settings_file_is_refused_even_with_none_there(self):
        for glob in ('settings.json', 'settings.local.json', '*.settings.json', '**/.claude/settings.json',
                     '{settings.json,a}', '*settings*.json'):
            for path in ({'path': 'WS'}, {}):
                self.assertTrue(self.call('Grep', {'pattern': 'x', 'glob': glob, 'output_mode': 'content', **path}), glob)
        for glob in ('*.json', '**/*.json', '*settings*', '!settings.json', 'settings.yaml'):
            self.assertIsNone(self.call('Grep', {'pattern': 'x', 'path': 'WS', 'glob': glob, 'output_mode': 'content'}), glob)

    def test_each_refusal_is_logged_with_the_check_name_and_no_part_of_the_secret(self):
        secret = 'fixture-value-never-logged'
        (self.ws / '.env').write_text(f'API_TOKEN={secret}\n')
        self.call('Bash', {'command': 'cat .env'})
        self.call('Bash', {'command': 'echo $API_TOKEN'})
        rows = self.rows()
        self.assertEqual([(r['hook'], r['blocked']) for r in rows], [('secret-read', True)] * 2)
        self.assertNotIn(secret, self.log.read_text())

    def test_log_mode_logs_and_lets_it_run_and_off_does_nothing(self):
        self.mode('log')
        self.assertIsNone(self.call('Bash', {'command': 'cat .env'}))
        self.assertEqual([(r['hook'], r['blocked']) for r in self.rows()], [('secret-read', False)])
        self.mode('off')
        self.assertIsNone(self.call('Bash', {'command': 'cat .env'}))
        self.assertEqual(len(self.rows()), 1)

    def test_the_check_starts_as_block_in_the_seeds(self):
        seeds = common.parse_yaml((HERE.parent / 'seeds' / 'workspace.yaml').read_text())
        self.assertEqual(seeds['hooks']['secret-read'], 'block')

    def test_the_masking_filter_masks_what_is_piped_through_it(self):
        out = subprocess.run([sys.executable, '-B', str(HERE / 'mask.py')], input='API_TOKEN=Zq8vT3kLmN0pQ7rS2uW5xY9a\n',
                             capture_output=True, text=True, check=True).stdout
        self.assertNotIn('Zq8vT3kLmN0pQ7rS2uW5xY9a', out)
        self.assertIn('<secret>', out)


class CredentialNames(unittest.TestCase):
    def test_a_path_is_compared_without_case_whole_so_a_differently_spelled_one_is_still_a_credential(self):
        for path in ('.ENV', '.Env.local', 'app/.ENV.production', '.SSH/id_rsa', '.Aws/credentials', '.GnuPG/pubring.kbx',
                     '.Claude/settings.json', '.CLAUDE/Settings.Local.JSON', 'Prod.Settings.JSON', 'Secrets.TXT', 'Server.PEM',
                     'ID_RSA', 'SLOTS/tracker.cfg', 'Api_Token.txt'):
            self.assertTrue(hooks.credential_file(path), path)
        for path in ('.ENV', '.Env.local', 'app/.ENV.production', '.Claude/settings.json', '.CLAUDE/Settings.Local.JSON',
                     '.PI/Settings.json', 'Prod.Settings.JSON'):
            self.assertTrue(hooks.secret_path(path), path)

    def test_the_examples_stay_allowed_in_any_case(self):
        for path in ('.env.example', '.ENV.EXAMPLE', '.Env.Sample', 'app/.ENV.sample', 'notes.txt', 'Report.CSV', 'Settings.json'):
            self.assertFalse(hooks.credential_file(path), path)
            self.assertFalse(hooks.secret_path(path), path)


if __name__ == '__main__':
    unittest.main()
