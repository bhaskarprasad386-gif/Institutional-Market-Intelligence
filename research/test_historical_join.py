import csv
import json
import tempfile
import unittest
from pathlib import Path
from historical_join import join_archive

class HistoricalJoinTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.archive=self.root/"archive";self.archive.mkdir()
        (self.archive/"2026-01-01.json").write_text(json.dumps({
            "marketDate":"2026-01-01","rows":[{"symbol":"ABC","series":"EQ","closePrice":99}]}))
    def csv(self,name,headers,rows):
        path=self.root/name
        with path.open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=headers);w.writeheader();w.writerows(rows)
        return path
    def run_join(self,adjusted="true",bench_date="2026-01-01"):
        stock=self.csv("stock.csv",["date","symbol","open","high","low","close","adjusted"],
                       [{"date":"2026-01-01","symbol":"ABC","open":100,"high":110,
                         "low":90,"close":105,"adjusted":adjusted}])
        bench=self.csv("bench.csv",["date","close"],[{"date":bench_date,"close":22000}])
        return join_archive(self.archive,stock,bench,symbol="ABC",
                            adjustment_source="verified corporate action source",
                            benchmark_source="index EOD",min_sessions=1)
    def test_aligned(self):
        x=self.run_join()
        self.assertTrue(x["eligible"])
        self.assertEqual(x["rows"][0]["benchmark_close"],"22000")
    def test_unadjusted_rejected(self):
        with self.assertRaises(ValueError):
            self.run_join(adjusted="false")
    def test_missing_benchmark_fails_closed(self):
        x=self.run_join(bench_date="2026-01-02")
        self.assertFalse(x["eligible"])
        self.assertEqual(x["rejected"]["missing_benchmark"],1)
    def test_missing_stock_fails_closed(self):
        stock=self.csv("stock.csv",["date","symbol","open","high","low","close","adjusted"],[])
        bench=self.csv("bench.csv",["date","close"],[{"date":"2026-01-01","close":22000}])
        result=join_archive(self.archive,stock,bench,symbol="ABC",
                            adjustment_source="verified",benchmark_source="index",min_sessions=1)
        self.assertFalse(result["eligible"])
        self.assertIn("INCOMPLETE_ARCHIVE_COVERAGE",result["quality_errors"])
    def test_close_archive_not_used_as_adjusted_close(self):
        x=self.run_join()
        self.assertEqual(x["rows"][0]["close"],"105")

if __name__=="__main__":
    unittest.main()
