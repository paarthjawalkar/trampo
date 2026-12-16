import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location('suite_runner', Path(__file__).resolve().parents[2] / 'scripts' / 'test.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class Outcome(unittest.TestCase):
    def test_a_passing_file_reports_its_count(self):
        self.assertEqual(runner.outcome(0, '....\n----\nRan 4 tests in 0.1s\n\nOK\n'), (True, 4))
        self.assertEqual(runner.outcome(0, 'Ran 3 tests in 1s\n\nOK (skipped=1)\n'), (True, 3))

    def test_a_failure_an_error_or_a_crash_before_the_count_fails(self):
        self.assertEqual(runner.outcome(1, 'Ran 4 tests in 0.1s\n\nFAILED (failures=1)\n'), (False, 4))
        self.assertEqual(runner.outcome(1, 'ImportError: no module named x\n'), (False, 0))
        self.assertEqual(runner.outcome(0, 'Ran 0 tests in 0.0s\n\nNO TESTS RAN\n'), (False, 0))


class Files(unittest.TestCase):
    def test_every_suite_file_is_found_and_the_largest_starts_first(self):
        found = runner.suite_files()
        self.assertIn('test_suite_runner', [f.stem for f in found])
        self.assertEqual(len(found), len(list(runner.SUITES.glob('test_*.py'))))
        sizes = [f.stat().st_size for f in found]
        self.assertEqual(sizes, sorted(sizes, reverse=True))


    def test_each_class_is_a_unit_with_its_count_and_the_largest_runs_first(self):
        found = runner.units([runner.SUITES / 'test_suite_runner.py'])
        self.assertEqual(dict(found), {'test_suite_runner.Outcome': 2, 'test_suite_runner.Files': 2})
        counts = [n for _, n in runner.units(runner.suite_files(['test_shellread']))]
        self.assertEqual(counts, sorted(counts, reverse=True))


if __name__ == '__main__':
    unittest.main()
