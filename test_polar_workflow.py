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
