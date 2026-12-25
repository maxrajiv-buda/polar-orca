import json
from pathlib import Path
import subprocess
import sys
from fractions import Fraction
from tempfile import TemporaryDirectory
import unittest

from polar_paired import exact_p, wilson95


class PairedEvidence(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("polar_workflow.py")), *args],
                              capture_output=True, text=True)

    def test_supported_exact_values_and_huge_bound(self):
        self.assertIsNone(exact_p(0, 0))
        self.assertEqual(exact_p(3, 0), Fraction(1, 4))
        self.assertEqual(exact_p(0, 3), Fraction(1, 4))
        self.assertEqual(exact_p(1, 1), 1)
        self.assertEqual(exact_p(10000, 0), Fraction(1, 1 << 9999))

    def test_wilson_small_samples_not_certain(self):
        self.assertLess(wilson95(1, 1)[0], 25)
        self.assertAlmostEqual(wilson95(1, 1)[1], 100)
        self.assertGreater(wilson95(0, 1)[1], 75)

    def test_demo_shows_weak_paired_evidence(self):
        result = self.run_cli("--demo", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        body = json.loads(result.stdout)
        report = body["paired_evidence"]
        self.assertEqual(0, report["baseline_pass_percent"])
        self.assertEqual(100, report["pass_gain_pp"])
        self.assertEqual(1, report["discordant_cases"])
        self.assertEqual(1, report["exact_two_sided_p"])
        self.assertIsNone(report["retention_percent"])
        self.assertEqual(100, body["group_evidence"]["product"]["pass_gain_pp"])

    def test_demo_gates_fail_closed(self):
        for flag, value, message in (
            ("--min-comparison-cases", "2", "not enough matched"),
            ("--min-baseline-pass-percent", "10", "baseline pass rate"),
            ("--min-discordant-cases", "2", "not enough changed"),
            ("--min-retention-percent", "0", "retention insufficient or undefined"),
            ("--significant-gain-alpha", ".05", "statistically significant"),
        ):
            with self.subTest(flag=flag):
                result = self.run_cli("--demo", "--json", flag, value)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(message, " ".join(json.loads(result.stdout)["blockers"]))

    def test_scoped_release_gates_are_independent_of_aggregate(self):
        with TemporaryDirectory() as temp:
            manifest, old, new, groups = [Path(temp) / name for name in ("m.jsonl","b.jsonl","n.jsonl","g.json")]
            ids = [str(n) for n in range(11)]
            groups.write_text(json.dumps({i: "first" if i != "10" else "second" for i in ids}))
            for path, rows in ((manifest, [{"id": i, "required": ["good"]} for i in ids]),
                               (old, [{"id": i, "answer": "good" if i in {"9","10"} else "bad"} for i in ids]),
                               (new, [{"id": i, "answer": "good" if i != "10" else "bad"} for i in ids])):
                path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            args = (*map(str, (manifest, old, new)), "--groups", str(groups), "--max-regressions", "1", "--json")
            for extra, status, key in (
                (("--significant-gain-alpha", ".05"), 0, None),
                (("--min-pass-gain-pp", "80"), 1, "paired pass-rate gain"),
                (("--min-retention-percent", "60"), 1, "retention insufficient"),
                (("--min-group-gain-pp", "0"), 1, "group 'second'"),
                (("--only-group", "first", "--min-group-gain-pp", "0"), 0, None),
            ):
                with self.subTest(extra=extra):
                    result = self.run_cli(*args, *extra)
                    self.assertEqual(result.returncode, status, result.stderr)
                    if key:
                        self.assertIn(key, " ".join(json.loads(result.stdout)["blockers"]))

    def test_nonfinite_or_invalid_thresholds_cannot_be_silently_ignored(self):
        for flag, value in (("--min-comparison-cases", "0"), ("--min-group-gain-pp", "nan"),
                            ("--significant-gain-alpha", "1"), ("--min-baseline-pass-percent", "101")):
            with self.subTest(flag=flag):
                self.assertEqual(self.run_cli("--demo", flag, value).returncode, 2)


if __name__ == "__main__":
    unittest.main()
