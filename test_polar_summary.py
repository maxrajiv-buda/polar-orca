import unittest
from polar_summary import summarize

def case(i,a,b):
    def score(state):
        return {"pass":state,"blank":False,"missing":[] if state else ["phrase"],"forbidden":[]}
    return {"id":i,"baseline":score(a),"candidate":score(b)}

class PolarSummary(unittest.TestCase):
    def test_groups_and_transitions(self):
        data={"cases":[case("one",True,False),case("two",False,True),case("three",True,True)]}
        report=summarize(data,{"one":"skills","two":"skills"})
        self.assertEqual(report["groups"]["skills"]["regression"],1)
        self.assertEqual(report["delta_percentage_points"],0)
        self.assertEqual(report["candidate_failure_reasons"],{"missing":1})
        self.assertEqual(report["changed_case_ids"],{"improvement":["two"],"regression":["one"]})
    def test_rejects_mismatches(self):
        data={"cases":[case("one",True,False)]}
        with self.assertRaises(ValueError):
            summarize(data,{"unknown":"skills"})
        with self.assertRaises(ValueError):
            summarize({"cases":data["cases"]*2},{})
