import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

def with_file(payload, reader):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "fixture"
        path.write_bytes(payload)
        return reader(path)
import polar_eval as target

class InputTest(unittest.TestCase):
    def test_row_limits_and_strict_ids(self):
        self.assertEqual(set(with_file(b'{"id":"a"}',target.read_rows)),{"a"})
        for payload in [b'{"id":"a","id":"b"}',b'{"id":" a"}',b'{"id":"\\u0000"}',b'{"id":"\xff"}']:
            with self.assertRaises(ValueError):
                with_file(payload,target.read_rows)
        with patch.object(target,"MAX_ROW_BYTES",2), self.assertRaises(ValueError):
            with_file(b'{"id":"a"}',target.read_rows)
        with patch.object(target,"MAX_ROWS",1), self.assertRaises(ValueError):
            with_file(b'{"id":"a"}\n{"id":"b"}',target.read_rows)
    def test_normalized_criteria(self):
        answers={"a":{"answer":"ok"}}
        for case in [{"required":["ok","OK!"]},{"required":["ok"],"forbidden":["OK!"]}]:
            with self.assertRaises(ValueError):
                target.evaluate({"a":case},answers,answers)
