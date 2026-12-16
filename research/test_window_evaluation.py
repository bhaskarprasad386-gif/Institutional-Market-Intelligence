import unittest
from unittest.mock import patch
from datetime import date
from window_evaluation import _months_before,evaluate_windows

class WindowEvaluationTests(unittest.TestCase):
    def test_month_end_leap(self):
        self.assertEqual(_months_before(date(2026,8,31),6),date(2026,2,28))
    def test_bad_warmup(self):
        with self.assertRaises(ValueError):
            evaluate_windows("a","b","c","d",symbol="ABC",min_warmup=2)
    @patch("window_evaluation.verify_manifest")
    def test_manifest_rejected_before_read(self,m):
        m.return_value={"eligible":False,"errors":["HASH_MISMATCH"]}
        result=evaluate_windows("a","b","c","d",symbol="ABC")
        self.assertFalse(result["eligible"])
        self.assertEqual(result["stage"],"PROVENANCE")
    @patch("window_evaluation.join_archive")
    @patch("window_evaluation.verify_manifest")
    @patch("window_evaluation.Path.read_text")
    def test_insufficient_warmup_does_not_claim_results(self,read,verify,join):
        read.return_value='{"stock":{"source_url":"a"},"benchmark":{"source_url":"b"}}'
        verify.return_value={"eligible":True}
        join.return_value={"eligible":True,"rows":[
            {"date":"2026-12-01","open":"100","high":"101","low":"99","close":"100","benchmark_close":"100"},
            {"date":"2026-12-02","open":"100","high":"101","low":"99","close":"100","benchmark_close":"100"}]}
        x=evaluate_windows("a","b","c","d",symbol="ABC",min_warmup=60)
        self.assertFalse(x["eligible"])
        self.assertFalse(x["windows"]["6"]["eligible"])
        self.assertFalse(x["windows"]["12"]["eligible"])
    @patch("window_evaluation.join_archive")
    @patch("window_evaluation.verify_manifest")
    @patch("window_evaluation.Path.read_text")
    def test_future_cutoff_rejected(self,read,verify,join):
        read.return_value='{"stock":{"source_url":"a"},"benchmark":{"source_url":"b"}}'
        verify.return_value={"eligible":True}
        join.return_value={"eligible":True,"rows":[
            {"date":"2026-12-01","open":"100","high":"101","low":"99","close":"100","benchmark_close":"100"}]}
        with self.assertRaises(ValueError):
            evaluate_windows("a","b","c","d",symbol="ABC",as_of="2026-12-10")

if __name__=="__main__":
    unittest.main()
