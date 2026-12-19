#!/usr/bin/env python3
"""The secret-read check: a call whose text would print a credential is refused before it runs. It reads the text of the
call, never what it prints, so it narrows the commonest leaks and is no sandbox."""
import json
import string
import subprocess
import sys
import tempfile
import unittest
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


# a search pattern or an indexed key path names a secret file or a key, and reads neither (issues #92 and #94)
NAMED_NOT_READ = (
    "jq '.sandbox.filesystem.allowWrite[-1]' w1.settings.json",
    "jq '.sandbox.filesystem.allowWrite[0]' w1.settings.json",
    "jq '.a[0][1]' w1.settings.json",
    "jq '.a.b[2].c' w1.settings.json",
    "grep -rn '.claude/settings.json' docs",
    "grep -rn '.claude/settings.json' docs/",
    "grep -n '.claude/settings.json' docs/a.md",
    "rg '.claude/settings.json' docs",
    "rg -n '.env' docs/a.md",
    "grep '.claude/settings.json'",
    "grep -n -- '.env' docs/a.md",
    "grep -n '.env' -- docs/a.md",
    "nohup grep -rn '.claude/settings.json' docs",
    "env LC_ALL=C grep -n '.claude/settings.json' docs/a.md",
)
# the same shapes reaching a secret, or a call the pattern rule cannot read safely: each still refused
NAMED_AND_READ = (
    "jq '.apiKeys[0]' w1.settings.json",
    "jq '.env[0]' w1.settings.json",
    "jq '.headers[0]' w1.settings.json",
    "jq '.a[0].token' w1.settings.json",
    "jq '.[0]' w1.settings.json",
    "jq '.a[]' w1.settings.json",
    "jq '.a[0:2]' w1.settings.json",
    "jq '.a[\"token\"]' w1.settings.json",
    "jq '.a[0] | .token' w1.settings.json",
    "grep -rn '.env' .",
    "rg '.env'",
    "grep -rn '.env' cfg",
    "grep -rn '.env' docs cfg",
    "grep -n '.env' docs/a.md .env",
    "grep '.env' .env",
    "grep '.env' < .env",
    "grep '.env' <.env",
    "grep '.env' nothere/.env",
    "grep \"$(cat .env)\" docs/a.md",
    "grep -T PORT .env docs/a.md",
    "grep -e '.env' docs/a.md",
    "grep -f .env docs/a.md",
    "grep -r x --include=.env .",
    "rg x -g '.env' .",
    "rg --glob .env x .",
    "grep -R '.env' docs",
    "rg -L '.env' docs",
    "rg --follow '.env' docs",
    "rg -r X '.env' .env",
    "rg -L PORT .env",
    "python3 -c \"print('see .claude/settings.json')\"",
    "sudo grep -rn '.claude/settings.json' docs",
    "grep -rn '.env' $HOME",
    "grep '.env' $F",
    "grep '.env' docs/*",
    "grep -rn '.env' ~",
    "grep -rn '.env' gone",
    "grep '.env' notes",
    "grep -r '.env' cfglink",
    "grep -n e e",
    "grep {API,.env}",
    "grep {API,.env.local}",
    "grep .env*",
    "grep -n .env*",
    "grep '{API,.env}' docs/a.md",
    "grep \\{API,.env\\} docs/a.md",
    "grep $'.env' docs/a.md",
    "grep -rn '.env'* docs",
    "grep =(cat .env) docs/a.md",
    "grep '.env'(.) docs/a.md",
    "grep PORT<.env",
    "grep -n PORT<.env",
    "grep 'PORT'<.env",
    "grep \"PORT\"<.env",
    "grep PORT<>.env",
    "grep PORT<.env.local",
    "grep -r PORT<.env e",
    "grep PORT<.env>out",
    "grep PORT>out<.env",
)
RG_REPLACE_READS = (
    "rg --hidden -r .env e",
    "rg --hidden -nr .env e",
    "rg --hidden -r .env -- e",
    "rg -r .env e",
    "rg -r .env.local e",
    "rg --replace .env e",
    "rg --replace=.env e",
)
VALUED_LETTERS = {'grep': set('ABCDdefm'), 'rg': set('ABCdEefgjMmrTt')}
PLAIN_PATTERN = string.ascii_letters + string.digits + '_-.:/@,+% ='
SECRET_REDIRECTS = ('<.env', '<>.env', '<.env>out', '>out<.env', '0<.env', '<.env.local')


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

    def test_a_pattern_or_indexed_key_naming_a_secret_is_not_a_read_and_a_real_read_still_is(self):
        (self.ws / '.env').write_text('PORT=1\n')
        (self.ws / 'docs').mkdir(exist_ok=True)
        (self.ws / 'docs' / 'a.md').write_text('x\n')
        (self.ws / 'cfg').mkdir(exist_ok=True)
        (self.ws / 'cfg' / '.env').write_text('K=1\n')
        (self.ws / 'notes').symlink_to(self.ws / '.env')
        (self.ws / 'cfglink').symlink_to(self.ws / 'cfg')
        (self.ws / 'e').symlink_to(self.ws / '.env')
        for cmd in NAMED_NOT_READ:
            with self.subTest(cmd):
                self.assertIsNone(self.call('Bash', {'command': cmd}))
        for cmd in NAMED_AND_READ:
            with self.subTest(cmd):
                self.assertTrue(self.call('Bash', {'command': cmd}))

    def test_a_redirect_stuck_to_the_pattern_is_still_a_read(self):
        (self.ws / '.env').write_text('PORT=1\n')
        (self.ws / 'docs').mkdir(exist_ok=True)
        (self.ws / 'docs' / 'a.md').write_text('x\n')
        for opts in ('', '-n ', '-rn ', '-- '):
            for pattern in ('PORT', "'PORT'", '"PORT"', '.env', 'a-b'):
                for redirect in SECRET_REDIRECTS:
                    cmd = f'grep {opts}{pattern}{redirect} docs/a.md'
                    with self.subTest(cmd):
                        self.assertTrue(self.call('Bash', {'command': cmd}))

    def test_no_option_allowed_before_the_pattern_takes_a_value_in_its_tool(self):
        for prog in ('grep', 'egrep', 'fgrep', 'rg'):
            tool = 'rg' if prog == 'rg' else 'grep'
            letters = {o for o in hooks.pattern_safe(prog) if len(o) == 1}
            with self.subTest(prog):
                self.assertTrue(letters)
                self.assertFalse(letters & VALUED_LETTERS[tool])

    def test_rg_replace_takes_the_next_word_so_the_pattern_is_the_one_after(self):
        (self.ws / '.env').write_text('PORT=1\n')
        (self.ws / 'e').mkdir()
        (self.ws / 'e' / 'f.txt').write_text('y\n')
        for cmd in RG_REPLACE_READS:
            with self.subTest(cmd):
                self.assertTrue(self.call('Bash', {'command': cmd}))

    def test_a_pattern_is_set_aside_only_when_every_character_is_plain(self):
        (self.ws / 'docs').mkdir(exist_ok=True)
        (self.ws / 'docs' / 'a.md').write_text('x\n')
        cwd = str(self.ws)
        for c in sorted(set(string.printable) - set(PLAIN_PATTERN)) + ['\u00e9']:
            toks = ['grep', '-n', f'a{c}b', 'docs/a.md']
            with self.subTest(repr(c)):
                self.assertIsNone(hooks.search_reads_secret(toks, toks, cwd))
        for c in PLAIN_PATTERN:
            toks = ['grep', '-n', f'a{c}b', 'docs/a.md']
            with self.subTest(repr(c)):
                self.assertIs(hooks.search_reads_secret(toks, toks, cwd), False)
        for pattern in ('=a', ''):
            toks = ['grep', '-n', pattern, 'docs/a.md']
            with self.subTest(repr(pattern)):
                self.assertIsNone(hooks.search_reads_secret(toks, toks, cwd))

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
