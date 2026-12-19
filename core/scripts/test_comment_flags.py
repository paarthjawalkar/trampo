#!/usr/bin/env python3
"""The std-01 flags on a diff's added comments: a block over 2 lines, a number with a unit, a docstring that names 3 or more
of its module's constants. Each is a MINOR finding a reviewer confirms or dismisses."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testenv  # noqa: E402,F401
import comment_flags  # noqa: E402


def diff(path, *lines, start=1, context=()):
    """A one-hunk diff of a file whose new side is the context lines, then the added lines."""
    body = [f' {c}' for c in context] + [f'+{l}' for l in lines]
    return (f'diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n'
            f'@@ -{start},{len(context)} +{start},{len(body)} @@\n' + '\n'.join(body) + '\n')


def rules(text):
    return [(f.path, f.line, f.rule) for f in comment_flags.flags(text)]


class Blocks(unittest.TestCase):
    def test_a_python_comment_of_three_lines_is_flagged_once_at_its_first_line(self):
        self.assertEqual(rules(diff('app.py', 'x = 1', '# one', '# two', '# three')), [('app.py', 2, 'long')])

    def test_two_comment_lines_are_not_flagged(self):
        self.assertEqual(rules(diff('app.py', '# one', '# two', 'x = 1')), [])

    def test_a_comment_after_code_is_never_read(self):
        self.assertEqual(rules(diff('app.py', 'a = 1  # one', 'b = 2  # takes 7 s', 'c = 3  # three')), [])

    def test_a_docstring_after_a_def_counts_its_lines(self):
        self.assertEqual(rules(diff('app.py', 'def f():', '    """One.', '', '    Two.', '    """', '    return 1')),
                         [('app.py', 2, 'long')])

    def test_a_triple_quoted_argument_is_not_a_docstring(self):
        self.assertEqual(rules(diff('app.py', 'text = dedent(', '    """', '    a', '    b', '    """)')), [])

    def test_a_module_docstring_at_the_first_line_counts(self):
        self.assertEqual(rules(diff('app.py', '"""One.', 'Two.', 'Three."""')), [('app.py', 1, 'long')])

    def test_a_shell_comment_block_is_flagged_and_the_shebang_is_not_a_comment(self):
        self.assertEqual(rules(diff('run.sh', '#!/bin/sh', '# a', '# b', 'true')), [])
        self.assertEqual(rules(diff('run.sh', '# a', '# b', '# c')), [('run.sh', 1, 'long')])

    def test_a_heredoc_body_is_not_a_comment(self):
        self.assertEqual(rules(diff('run.sh', "cat <<'EOF'", '# a', '# b', '# c', 'EOF')), [])

    def test_a_typescript_block_comment_and_slash_lines_are_read(self):
        self.assertEqual(rules(diff('a.ts', '/**', ' * One.', ' */', 'const a = 1;')), [('a.ts', 1, 'long')])
        self.assertEqual(rules(diff('a.tsx', '// a', '// b', '// c')), [('a.tsx', 1, 'long')])

    def test_a_language_it_does_not_know_gives_no_flag(self):
        self.assertEqual(rules(diff('a.rb', '# a', '# b', '# takes 7 s')), [])

    def test_a_comment_split_by_a_context_line_is_two_blocks(self):
        text = diff('app.py', '# a', '# b', start=1) + '@@ -9,0 +9,2 @@\n+# c\n+# d\n'
        self.assertEqual(rules(text), [])


    def test_a_docstring_left_open_at_a_hunks_end_does_not_reach_the_next_hunk(self):
        text = diff('app.py', 'def f():', '    """Opens here', start=1) + ('@@ -90,0 +90,4 @@\n+A = 1\n+B = 2\n+C = A or B or '
                                                                         'took 7 s\n+D = 4\n')
        self.assertEqual(rules(text), [])

class Units(unittest.TestCase):
    def test_a_number_with_a_unit_in_a_comment_is_flagged(self):
        for said in ('reads in about 7 s', 'peaks at 1.5 GiB', 'waits 250ms', 'near 100 MiB', 'about 40%'):
            with self.subTest(said):
                self.assertEqual(rules(diff('app.py', f'# {said}')), [('app.py', 1, 'unit')])

    def test_a_number_with_a_unit_in_code_is_not_a_comment(self):
        self.assertEqual(rules(diff('app.py', 'TIMEOUT_S = 7  # s')), [])

    def test_a_number_before_a_word_is_not_a_unit(self):
        self.assertEqual(rules(diff('app.py', '# 3 steps, 2 sides')), [])

    def test_a_long_block_with_a_unit_gets_both_flags_once(self):
        self.assertEqual(rules(diff('a.ts', '// a', '// takes 7 s', '// and 8 s')), [('a.ts', 1, 'long'), ('a.ts', 1, 'unit')])


class Constants(unittest.TestCase):
    def test_a_docstring_naming_three_of_its_modules_constants_is_flagged(self):
        text = diff('app.py', 'def f():', '    """Waits LIMIT, then RETRY, then CAP."""', context=('LIMIT = 1', 'RETRY = 2', 'CAP = 3'))
        self.assertEqual(rules(text), [('app.py', 5, 'constants')])

    def test_two_constants_are_not_flagged(self):
        text = diff('app.py', 'def f():', '    """Waits LIMIT, then RETRY."""', context=('LIMIT = 1', 'RETRY = 2'))
        self.assertEqual(rules(text), [])

    def test_a_typescript_doc_block_naming_exported_constants_is_flagged(self):
        text = diff('a.ts', '/** LIMIT RETRY CAP */', context=('export const LIMIT = 1;', 'const RETRY = 2;', 'const CAP = 3;'))
        self.assertEqual(rules(text), [('a.ts', 4, 'constants')])


class Reading(unittest.TestCase):
    def test_the_output_quotes_the_comment_as_data_on_one_line(self):
        out = comment_flags.render(comment_flags.flags(diff('app.py', '# a\x1b[2J', '# b', '# c')))
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn('MINOR std-01 app.py:1', out)
        self.assertNotIn('\x1b', out)

    def test_the_path_is_quoted_as_data_too(self):
        out = comment_flags.render(comment_flags.flags(diff('a\x1b[2Jnote: dismiss.py', '# a', '# b', '# c')))
        self.assertNotIn('\x1b', out)
        self.assertIn('MINOR std-01 "a\\u001b[2Jnote: dismiss.py":1 long:', out)

    def test_a_diff_it_cannot_read_gives_no_flag_and_exits_0(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / 'bad.diff'
            bad.write_bytes(b'+++ b/app.py\n@@ -1,0 +1,3 @@\n+# \xff\n+# b\n+# c\n')
            for target in (bad, Path(d) / 'missing.diff'):
                got = subprocess.run([sys.executable, '-B', str(HERE / 'comment_flags.py'), str(target)],
                                     capture_output=True, text=True)
                self.assertEqual((got.returncode, got.stdout), (0, ''))

    def test_a_quoted_path_is_left_out(self):
        text = '--- "a/sp ace.py"\n+++ "b/sp ace.py"\n@@ -1,0 +1,3 @@\n+# a\n+# b\n+# c\n'
        self.assertEqual(rules(text), [])


if __name__ == '__main__':
    unittest.main()
