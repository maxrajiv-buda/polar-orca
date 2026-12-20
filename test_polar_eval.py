import unittest
from polar_eval import evaluate
class Polar(unittest.TestCase):
    def test_paired(self):
        cases={"a":{"required":["sell"],"forbidden":["buy now"]}}
        baseline={"a":{"answer":"SELL."}}
        self.assertEqual(evaluate(cases,baseline,{"a":{"answer":"resell"}})["regressions"],1)
        self.assertEqual(evaluate(cases,baseline,{"a":{"answer":"Sell, buy-now."}})["candidate_passed"],0)
        self.assertEqual(evaluate(cases,baseline,{"a":{"answer":"Sell it"}})["candidate_passed"],1)
    def test_unaligned(self):
        with self.assertRaises(ValueError):
            evaluate({"a":{}},{"a":{}},{"b":{}})
