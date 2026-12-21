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

    def test_explicit_group_cannot_hide_unmapped_rows(self):
        data = {"cases":[case("a",True,True),case("b",True,False)]}
        with self.assertRaisesRegex(ValueError, "would hide cases"):
            summarize(data,{"a":"ungrouped"})
        self.assertEqual(summarize(data,{"a":"ungrouped","b":"ungrouped"})["groups"]["ungrouped"]["regression"],1)

    def test_report_envelope_counts_must_agree_with_evidence(self):
        data = {"cases":[case("one",True,False)],"candidate_passed":0,"baseline_passed":1,"regressions":1}
        self.assertEqual(summarize(data,{})["transitions"]["regression"],1)
        with self.assertRaisesRegex(ValueError,"candidate_passed contradicts"):
            summarize({**data,"candidate_passed":1},{})
        with self.assertRaisesRegex(ValueError,"regressions contradicts"):
            summarize({**data,"regressions":True},{})

    def test_imported_case_ids_cannot_be_blank_unsafe_or_padded(self):
        for bad in ("", " a", "a\u0000", "x"*129):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,"invalid case ID"):
                summarize({"cases":[case(bad,True,False)]},{})
