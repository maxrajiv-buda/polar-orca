"""Exercise the actual offline CLI. All answers and criteria are fictional."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI = Path(__file__).with_name("polar_workflow.py")


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest, self.baseline, self.candidate, self.groups = [
            self.root / filename for filename in ("manifest", "baseline", "candidate", "groups")]
        self.expected = self.root / "expected.json"
        self.report = self.root / "report.json"
        self.manifest.write_bytes(b'{"id":"a","required":["good"]}\r\n\n{"id":"b","required":["good"],"critical":true}\n')
        self.baseline.write_bytes(b'{"id":"a","answer":"bad"}\n{"id":"b","answer":"good"}\n')
        self.candidate.write_bytes(b'{"id":"a","answer":"good"}\n{"id":"b","answer":"bad"}\n')
        self.groups.write_bytes(b'{"a":"first","b":"second"}\n')
        self.paths = dict(manifest=self.manifest, baseline=self.baseline, candidate=self.candidate, groups=self.groups)
        self.hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in self.paths.items()}
        lock = {k: v for k,v in self.hashes.items() if k != "candidate"}
        self.expected.write_text(json.dumps(lock))

    def run_cli(self, *args, groups=True, pinned=True, use_demo=False):
        prefix = ["--demo"] if use_demo else [str(self.manifest), str(self.baseline), str(self.candidate)]
        if not use_demo:
            if groups:
                prefix += ["--groups", str(self.groups)]
            if pinned:
                prefix += ["--expected-inputs", str(self.expected)]
        return subprocess.run([sys.executable, str(CLI), *prefix, "--json", *args],
                              capture_output=True, text=True)

    def test_exact_consumed_bytes_and_scope_are_visible(self):
        result = self.run_cli("--only-group", "first")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["report_version"], 2)
        self.assertEqual(report["input_evidence"], dict(kind="saved_answers", sha256=self.hashes,
            pinned_input_roles=["baseline","groups","manifest"], full_cases=2, selected_cases=1,
            excluded_cases=1, scope="selected_groups"))
        self.assertEqual(report["summary"]["total"], 1)
        self.assertNotIn("answer", report["input_evidence"]["sha256"])

    def test_pin_rejects_changed_baseline_manifest_and_group(self):
        for role in ("manifest", "baseline", "groups"):
            with self.subTest(role=role):
                path = self.paths[role]
                original = path.read_bytes()
                try:
                    path.write_bytes(original+b" ")
                    result = self.run_cli("--max-regressions", "1")
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("input fingerprint mismatch: "+role,result.stderr)
                finally:
                    path.write_bytes(original)

    def test_replay_detects_same_score_with_edited_candidate(self):
        flags=("--max-regressions","1","--case-report","all")
        original=self.run_cli(*flags)
        self.assertEqual(original.returncode,0,original.stderr)
        self.report.write_text(original.stdout)
        replay=self.run_cli(*flags,"--verify-report",str(self.report))
        self.assertEqual(replay.returncode,0,replay.stderr)
        self.assertEqual(replay.stdout,original.stdout)
        self.candidate.write_bytes(self.candidate.read_bytes().replace(b'"good"',b'"good enough"'))
        edited=self.run_cli(*flags)
        self.assertEqual(json.loads(edited.stdout)["summary"],json.loads(original.stdout)["summary"])
        replay=self.run_cli(*flags,"--verify-report",str(self.report))
        self.assertEqual(replay.returncode,2,replay.stderr)
        self.assertIn("saved report does not reproduce",replay.stderr)

    def test_replay_checks_policy_and_tampered_gate_decision(self):
        original=self.run_cli("--max-regressions","0")
        self.assertEqual(original.returncode,1,original.stderr)
        self.report.write_text(original.stdout)
        self.assertEqual(self.run_cli("--max-regressions","0","--verify-report",str(self.report)).returncode,1)
        self.assertEqual(self.run_cli("--max-regressions","1","--verify-report",str(self.report)).returncode,2)
        altered=json.loads(original.stdout);altered["passed"]=0  # False and 0 must not compare equal
        self.report.write_text(json.dumps(altered))
        self.assertEqual(self.run_cli("--max-regressions","0","--verify-report",str(self.report)).returncode,2)

    def test_missing_groups_explicitly_pinned_and_demo_labeled(self):
        lock={"manifest":self.hashes["manifest"],"baseline":self.hashes["baseline"],"groups":None}
        self.expected.write_text(json.dumps(lock))
        self.assertEqual(self.run_cli("--max-regressions","1",groups=False).returncode,0)
        self.assertEqual(self.run_cli("--max-regressions","1").returncode,2)
        demo=self.run_cli(use_demo=True)
        self.assertEqual(json.loads(demo.stdout)["input_evidence"]["kind"],"synthetic_demo")
        self.assertTrue(all(v is None for v in json.loads(demo.stdout)["input_evidence"]["sha256"].values()))

    def test_lock_rejects_malformed_or_untrusted_role_names(self):
        for value in ({}, {"manifest":self.hashes["manifest"],"baseline":self.hashes["baseline"],"groups":7},
                      {**self.hashes,"unknown":"x"}):
            self.expected.write_text(json.dumps(value))
            self.assertEqual(self.run_cli().returncode,2)
        self.expected.write_text('{"manifest":"x","manifest":"y","baseline":"z","groups":null}')
        self.assertEqual(self.run_cli().returncode,2)


if __name__ == "__main__":
    unittest.main()
