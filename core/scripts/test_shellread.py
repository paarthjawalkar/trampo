#!/usr/bin/env python3
"""The one reader of shell command text: what it sees as running, as a write onto a guarded file, and as a push
that skips git's hooks. The cases under Ceilings pass on purpose: they are what a text reader cannot see."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402,F401
import shellread as sr  # noqa: E402

NAMES = ['approvals.jsonl']


class Live(unittest.TestCase):
    def test_segments_split_outside_quotes_only(self):
        self.assertEqual(sr.segments('a "b; c" && d | e'), ['a "b; c" ', '', ' d ', ' e'])

    def test_text_that_cannot_run_is_not_a_run(self):
        self.assertNotIn('deliver.sh', sr.live("grep -n 'deliver.sh --to client' notes.md"))
        self.assertNotIn('deliver.sh', sr.live("cat > plan.md <<'EOF'\nrun deliver.sh --to client\nEOF"))
        self.assertNotIn('deliver.sh', sr.live('git log --grep "deliver.sh"'))

    def test_text_that_can_still_reach_a_shell_stays(self):
        self.assertIn('deliver.sh', sr.live('grep -l x * | xargs ./deliver.sh'))
        self.assertIn('deliver.sh', sr.live('cat <<EOF | sh\n./deliver.sh\nEOF'))
        self.assertIn('deliver.sh', sr.live("cat > x <<'EOF'\n$(./deliver.sh)\nEOF"))
        self.assertIn('deliver.sh', sr.live('rg --pre ./deliver.sh x'))
        self.assertIn('deliver.sh', sr.live('echo ok; ./deliver.sh'))


    def test_a_note_fed_to_cat_after_a_directory_change_is_not_run(self):
        ran = lambda c: '\n'.join(text for text, _ in sr.run(c))
        for cmd in ("cd notes && cat >> state.md <<'EOF'\nrun deliver.sh --to client\nEOF",
                    "mkdir -p n; cat > n/plan.md <<'EOF'\nrun deliver.sh --to client\nEOF"):
            self.assertNotIn('deliver.sh', ran(cmd), cmd)
            self.assertIn('state.md' if 'state' in cmd else 'plan.md', ran(cmd), cmd)
        for cmd in ("cd n && cat <<'EOF' | sh\n./deliver.sh\nEOF", "./deliver.sh && cat > x <<'EOF'\nok\nEOF"):
            self.assertIn('deliver.sh', ran(cmd), cmd)


class Writes(unittest.TestCase):
    def w(self, cmd):
        return sr.shell_write(cmd, NAMES)

    def test_the_write_forms_an_assistant_reaches_for_are_seen(self):
        for cmd in ('echo x >> state/approvals.jsonl', 'echo x | tee -a state/approvals.jsonl', "sed -i '' s/no/yes/ state/approvals.jsonl",
                    'cp /tmp/a state/approvals.jsonl', 'mv /tmp/a "state/approvals.jsonl"', 'truncate -s 0 state/approvals.jsonl',
                    'F=state/approvals.jsonl; echo x > $F', "python3 -c \"open('state/approvals.jsonl','a').write('x')\"",
                    'dd if=/tmp/a of=state/approvals.jsonl'):
            self.assertTrue(self.w(cmd), cmd)

    def test_reads_pass(self):
        for cmd in ('cat state/approvals.jsonl', 'grep answer state/approvals.jsonl > /tmp/out', 'cp state/approvals.jsonl /tmp/copy',
                    'tail -3 state/approvals.jsonl | python3 -m json.tool', 'echo x > other.jsonl'):
            self.assertFalse(self.w(cmd), cmd)

    def test_by_target_a_script_counts_a_path_it_holds_as_a_string_and_not_one_its_text_only_mentions(self):
        rel = 'sessions/w-2/report.md'
        mentions = ("python3 - <<'EOF'\nfrom pathlib import Path\np = Path('sessions/w-2/brief.md')\n"
                    "p.write_text('The worker writes sessions/w-2/report.md when it is done.')\nEOF")
        holds = "python3 - <<'EOF'\nfrom pathlib import Path\np = Path('sessions/w-2/report.md')\np.write_text('done')\nEOF"
        self.assertFalse(sr.shell_write(mentions, [rel], by_target=True))
        self.assertTrue(sr.shell_write(mentions, [rel]), 'a gate still reads every mention')
        self.assertTrue(sr.shell_write(holds, [rel], by_target=True))
        self.assertTrue(sr.shell_write(f"python3 -c \"open('{self.ws_rel(rel)}','a').write('x')\"", [rel], by_target=True))

    def ws_rel(self, rel):
        return f'/work/space/{rel}'


class Push(unittest.TestCase):
    def test_a_push_that_names_a_hook_skipping_word_is_seen(self):
        for cmd in ('git push --no-verify origin main', 'git -c core.hooksPath=/dev/null push', 'GIT_CONFIG_GLOBAL=/dev/null git push',
                    'git -c alias.p=push p', "git pu''sh --no-verify", 'git commit -m x && git push --no-verify'):
            self.assertTrue(sr.push_bypass(cmd), cmd)

    def test_a_plain_push_and_words_that_only_name_it_pass(self):
        for cmd in ('git push origin HEAD:main', 'git commit -m "never push with --no-verify"', 'echo "git push --no-verify"',
                    "grep -rn 'push --no-verify' docs/", 'git commit --no-verify -m wip', 'grep -rn "push --no-verify" docs 2> /dev/null',
                    'grep -rn "push --no-verify" docs >& /dev/null', "grep -rn 'push --no-verify' docs 2>errors.log"):
            self.assertFalse(sr.push_bypass(cmd), cmd)

    def test_words_that_only_name_it_are_read_whole_once_the_line_could_run_them(self):
        self.assertTrue(sr.push_bypass('echo "git push --no-verify" | sh'))
        self.assertTrue(sr.push_bypass('echo "git push --no-verify" > run.sh'))
        self.assertTrue(sr.push_bypass('x=$(echo push); git $x --no-verify'))


class PipedPush(unittest.TestCase):
    def test_a_push_or_the_check_piped_through_a_filter_is_seen(self):
        for cmd in ('git push origin main | tail -3', 'git push origin main 2>&1 | head', 'git push |& grep -v x',
                    'python3 core/scripts/prepush.py run . origin < refs.txt | tail', 'git -C ws push origin HEAD:main | cat && echo pushed',
                    'git push origin main | tail; echo $?'):
            self.assertTrue(sr.piped_push(cmd), cmd)

    def test_a_plain_push_a_filter_in_front_and_a_pipefail_line_pass(self):
        for cmd in ('git push origin main', 'git push origin main > /tmp/out.txt 2>&1', 'git log | head -3', 'git status || git push',
                    'git commit -m "push | tail"', 'echo "git push | tail"', 'set -o pipefail; git push origin main | tail -3'):
            self.assertFalse(sr.piped_push(cmd), cmd)


class AVariableThatRunsAProgram(unittest.TestCase):
    """git and less run a program that a variable set in front of them names, so a part that sets one only reads
    nothing: it is read whole, like any other program."""

    def test_the_write_checks_see_the_write_it_runs(self):
        for cmd in ("GIT_EXTERNAL_DIFF='sh${IFS}-c${IFS}echo${IFS}x>state/approvals.jsonl' git diff",
                    "LESSOPEN='|echo${IFS}x>state/approvals.jsonl;cat${IFS}%s' less notes.md",
                    "GIT_EXTERNAL_DIFF='sh -c \"echo x > state/approvals.jsonl\"' git diff"):
            self.assertTrue(sr.shell_write(sr.write_texts(cmd), NAMES, raw=True), cmd)

    def test_the_run_checks_see_the_program_it_runs(self):
        for cmd in ('GIT_EXTERNAL_DIFF=./deliver.sh git diff', "LESSOPEN='|./deliver.sh${IFS}%s' less notes.md"):
            self.assertIn('deliver.sh', '\n'.join(text for text, _ in sr.run(cmd)), cmd)


class SearchesWithALog(unittest.TestCase):
    def test_a_search_that_keeps_its_errors_in_a_log_only_reads(self):
        self.assertEqual(sr.run('grep -rn deploy docs 2>/tmp/err'), [])
        self.assertEqual(sr.run('grep -rn "deploy" docs > "/dev/null"'), [])


class Ceilings(unittest.TestCase):
    """Ways around a reader of typed text. Each is listed in docs/decisions.md; none is closed here."""

    def test_a_script_file_hides_the_command(self):
        self.assertNotIn('deliver.sh', sr.live('sh ./wrapper.sh'))

    def test_a_script_saved_as_a_note_and_run_in_the_next_call_hides_the_write(self):
        self.assertFalse(sr.shell_write(sr.write_texts("cat > /tmp/x.sh <<'EOF'\necho x > workspace.yaml\nEOF"), ['workspace.yaml']))

    def test_a_quoted_path_with_a_space_in_it_hides_the_file(self):
        self.assertFalse(sr.shell_write(sr.write_texts('cat a >> "/tmp/a b/workspace.yaml"'), ['workspace.yaml']))

    def test_a_name_built_at_run_time_hides_the_file(self):
        self.assertFalse(sr.shell_write('d=state; n=approvals; echo x > $d/$n.jsonl', NAMES))

    def test_a_directory_change_hides_the_ledger_and_the_control_folders(self):
        self.assertFalse(sr.shell_write('cd telemetry/events && echo x >> s1.jsonl', [r'telemetry/events/[^\s;&|<>"\']*\.jsonl'], raw=True))
        self.assertFalse(sr.shell_write('cd slots && echo x > tracker.md', [r'(?<![\w.-])slots/[^\s;&|<>"\']*'], raw=True))

    def test_a_git_name_set_by_a_file_or_an_environment_variable_is_not_seen(self):
        self.assertFalse(sr.sets_git_name('printf "[user]\\nname = X\\n" | git config --file /tmp/c --add user.email x'))
        self.assertFalse(sr.sets_git_name('GIT_AUTHOR_NAME=X git commit -m y'))

    def test_a_comment_is_not_an_argument_but_a_quoted_hash_is(self):
        self.assertEqual(sr.words('run a # b'), [['run', 'a']])
        self.assertEqual(sr.words('run "a # b"'), [['run', 'a # b']])

    def test_a_hash_inside_a_word_is_part_of_it_as_a_shell_reads_it(self):
        self.assertEqual(sr.words('run.py validate code#7'), [['run.py', 'validate', 'code#7']])
        self.assertEqual(sr.words('slot.py . code-host merge code#7 && echo $# x#y # gone'),
                         [['slot.py', '.', 'code-host', 'merge', 'code#7'], ['echo', '$#', 'x#y']])
        self.assertEqual(sr.words('run a\\ #b c'), [['run', 'a #b', 'c']])
        self.assertEqual(sr.words('#gone\nrun a'), [['run', 'a']])

    def test_another_language_hides_the_push(self):
        self.assertFalse(sr.push_bypass("python3 -c \"import subprocess as s; s.run(['git','pu'+'sh','--no-'+'verify'])\""))


if __name__ == '__main__':
    unittest.main()
