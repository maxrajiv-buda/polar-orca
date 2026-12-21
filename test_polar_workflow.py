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
