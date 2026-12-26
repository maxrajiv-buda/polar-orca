import json
from pathlib import Path
import subprocess
import sys
import unittest

class Workflow(unittest.TestCase):
    def run_cli(self,*args):
        return subprocess.run([sys.executable,str(Path(__file__).with_name("polar_workflow.py")),*args],
                              text=True,capture_output=True)
    def test_demo_and_gates(self):
        success=self.run_cli("--demo","--json","--min-pass-percent","100")
        self.assertEqual(success.returncode,0,success.stderr)
        self.assertTrue(json.loads(success.stdout)["passed"])
        self.assertEqual(self.run_cli("--demo","--max-regressions","-1").returncode,2)
    def test_no_inputs_rejected(self):
        self.assertEqual(self.run_cli().returncode,2)

    def test_shared_group_validation_rejects_ambiguous_or_malformed_json(self):
        from polar_summary import MAX_GROUP_BYTES, read_groups
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            groups = Path(directory) / "groups.json"
            for content, detail in [
                (b'{"sample":"first","sample":"last"}', "duplicate object key"),
                (b'{"sample":NaN}', "non-JSON numeric constant"),
                (b'{"sample":"\\u0000"}', "nonblank printable"),
                (b'{"sample":"   "}', "nonblank printable"),
                (b'{"sample":"\xff"}', "invalid JSON"),
                (b" " * (MAX_GROUP_BYTES + 1), "exceeds"),
            ]:
                with self.subTest(detail=detail):
                    groups.write_bytes(content)
                    with self.assertRaisesRegex(ValueError, detail):
                        read_groups(groups)
            groups.write_text('{"sample":"Product"}', encoding="utf-8")
            self.assertEqual(read_groups(groups), {"sample": "Product"})

    def test_cli_rejects_duplicate_groups_in_both_entry_points(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            files = [root / name for name in ("manifest.jsonl", "base.jsonl", "candidate.jsonl")]
            files[0].write_text('{"id":"sample","required":["feedback"]}\n', encoding="utf-8")
            for path in files[1:]:
                path.write_text('{"id":"sample","answer":"Collect feedback"}\n', encoding="utf-8")
            report = root / "report.json"
            report.write_text('{"cases":[]}', encoding="utf-8")
            groups = root / "groups.json"
            groups.write_text('{"sample":"first","sample":"last"}', encoding="utf-8")
            self.assertEqual(self.run_cli(*map(str, files), "--groups", str(groups)).returncode, 2)
            summary = subprocess.run([sys.executable, str(Path(__file__).with_name("polar_summary.py")),
                                      str(report), "--groups", str(groups)], text=True, capture_output=True)
            self.assertEqual(summary.returncode, 2)
            self.assertIn("duplicate object key", summary.stderr)

    def test_group_floor_blocks_a_weak_segment_hidden_by_aggregate(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest, baseline, candidate = [root / name for name in ("cases.jsonl", "baseline.jsonl", "candidate.jsonl")]
            ids = ["strong-a", "strong-b", "strong-c", "weak"]
            def put(path, rows):
                path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            put(manifest, [{"id": id, "required": ["feedback"]} for id in ids])
            put(baseline, [{"id": id, "answer": "Not addressed."} for id in ids])
            put(candidate, [{"id": id, "answer": "Not addressed." if id == "weak" else "Give feedback."} for id in ids])
            groups = root / "groups.json"
            groups.write_text(json.dumps({id: "strong" if id != "weak" else "review" for id in ids}), encoding="utf-8")
            prefix = (*map(str, (manifest, baseline, candidate)), "--groups", str(groups), "--min-pass-percent", "75", "--json")
            self.assertEqual(self.run_cli(*prefix).returncode, 0)
            result = self.run_cli(*prefix, "--min-group-pass-percent", "50")
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["candidate_pass_percent"], 75)
            self.assertEqual(report["group_pass_percent"], {"review":0, "strong":100})
            self.assertIn("group 'review'", report["blockers"][0])
            self.assertEqual(self.run_cli(*prefix, "--min-group-pass-percent", "nan").returncode, 2)

    def test_segment_evidence_gates_and_complete_mapping(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest, baseline, candidate = [root / name for name in ("manifest", "baseline", "candidate")]
            def write(path, rows):
                path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            write(manifest, [{"id": key, "required": ["feedback"]} for key in ("a", "b")])
            write(baseline, [{"id": key, "answer": "Give feedback"} for key in ("a", "b")])
            write(candidate, [{"id": "a", "answer": "Give feedback"}, {"id": "b", "answer": "Nothing"}])
            groups = root / "groups"
            groups.write_text('{"a":"good","b":"review"}', encoding="utf-8")
            prefix = (*map(str,(manifest,baseline,candidate)), "--groups",str(groups),"--max-regressions","1","--json")
            ok = self.run_cli(*prefix)
            self.assertEqual(ok.returncode,0,ok.stderr)
            report = json.loads(ok.stdout)
            self.assertEqual(report["group_evidence"]["review"], {"cases":1,"baseline_pass_percent":100,"candidate_pass_percent":0,"regressions":1,"pass_gain_pp":-100})
            for args, expected in [
                (("--max-group-regressions","0"), "group 'review': regression budget exceeded"),
                (("--min-group-cases","2"), "group 'review': only 1 cases, minimum is 2"),
            ]:
                result = self.run_cli(*prefix,*args)
                self.assertEqual(result.returncode,1)
                self.assertIn(expected,json.loads(result.stdout)["blockers"])
            groups.write_text('{"a":"good"}', encoding="utf-8")
            result = self.run_cli(*prefix,"--require-group-mapping")
            self.assertEqual(result.returncode,2)
            self.assertIn("1 cases have no group mapping: 'b'",result.stderr)

    def test_case_evidence_and_critical_demo_are_safe_and_bounded(self):
        result = self.run_cli("--demo", "--require-critical-pass", "--only-group", "product",
                              "--case-report", "changed", "--max-case-rows", "1", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["critical_evidence"], {"cases":1,"failed":0})
        self.assertEqual(report["selected_groups"], ["product"])
        self.assertEqual(report["case_report"]["rows"][0]["outcome"], "improvement")
        self.assertEqual(report["case_report"]["matched"], 1)
        self.assertNotIn("Collect customer feedback", result.stdout)
        self.assertEqual(self.run_cli("--demo","--only-group","unknown").returncode, 2)
        self.assertEqual(self.run_cli("--demo","--max-case-rows","0").returncode, 2)

    def test_release_evidence_requires_full_locked_inputs_and_declared_floors(self):
        import hashlib
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest, baseline, candidate, groups, lock = [root / n for n in ("manifest", "baseline", "candidate", "groups", "lock")]
            manifest.write_text('{"id":"a","required":["feedback"],"critical":true}\\n{"id":"b","required":["feedback"]}\\n'.replace('\\n', '\n'))
            baseline.write_text('{"id":"a","answer":"No"}\\n{"id":"b","answer":"feedback"}\\n'.replace('\\n', '\n'))
            candidate.write_text('{"id":"a","answer":"feedback"}\\n{"id":"b","answer":"feedback"}\\n'.replace('\\n', '\n'))
            groups.write_text('{"a":"product","b":"product"}')
            pins = {role: hashlib.sha256(path.read_bytes()).hexdigest()
                    for role, path in zip(("manifest", "baseline", "candidate", "groups"), (manifest, baseline, candidate, groups))}
            lock.write_text(json.dumps(pins))
            prefix = (*map(str, (manifest, baseline, candidate)), "--groups", str(groups),
                      "--expected-inputs", str(lock), "--release-evidence", "--json",
                      "--min-comparison-cases", "2", "--min-group-cases", "2",
                      "--min-pass-percent", "100", "--min-group-pass-percent", "100")
            result = self.run_cli(*prefix)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["release_evidence"]["model_quality_certified"])
            self.assertTrue(report["applied_policy"]["require_critical_pass"])
            self.assertEqual(self.run_cli(*prefix, "--only-group", "product").returncode, 2)
            lock.write_text(json.dumps({k: v for k, v in pins.items() if k != "candidate"}))
            self.assertEqual(self.run_cli(*prefix).returncode, 2)
            lock.write_text(json.dumps(pins))
            candidate.write_text('{"id":"a","answer":"No"}\\n{"id":"b","answer":"feedback"}\\n'.replace('\\n', '\n'))
            pins["candidate"] = hashlib.sha256(candidate.read_bytes()).hexdigest()
            lock.write_text(json.dumps(pins))
            failed = self.run_cli(*prefix)
            self.assertEqual(failed.returncode, 1, failed.stderr)
            self.assertIn("critical cases failed", failed.stdout)
            self.assertEqual(self.run_cli("--demo", "--release-evidence").returncode, 2)
