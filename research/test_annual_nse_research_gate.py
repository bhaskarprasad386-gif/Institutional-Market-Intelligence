import csv,tempfile,unittest
from pathlib import Path
from annual_nse_research_gate import evaluate_verified_exports
class ResearchGateTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.p=Path(t.name)/"verified.csv"
    def write(self,rows):
        with self.p.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["symbol","date","open","high","low","close","source_id","raw_unadjusted"])
            w.writerows(rows)
    def row(self,day,raw="true"):
        return ["ABC",day,100,110,90,105,"reference-id",raw]
    def test_raw_prices_fail_closed(self):
        self.write([self.row("2022-01-03"),self.row("2022-01-04")])
        x=evaluate_verified_exports([self.p],min_sessions=2)
        self.assertFalse(x["research_eligible"])
        self.assertIn("UNADJUSTED_OHLC",x["blocked_symbols"][0]["reasons"])
    def test_adjusted_flag_allows_quality_gate_only(self):
        self.write([self.row("2022-01-03","false"),self.row("2022-01-04","false")])
        x=evaluate_verified_exports([self.p],min_sessions=2)
        self.assertTrue(x["research_eligible"])
        self.assertEqual(x["eligible_symbols"][0]["sessions"],2)
    def test_cross_file_collision_blocks(self):
        self.write([self.row("2022-01-03","false"),self.row("2022-01-04","false")])
        x=evaluate_verified_exports([self.p,self.p],min_sessions=2)
        self.assertFalse(x["research_eligible"])
        self.assertEqual(x["collision_count"],2)
    def test_bad_ohlc_rejected(self):
        self.write([["ABC","2022-01-03",100,90,95,105,"ref","false"]])
        self.assertEqual(evaluate_verified_exports([self.p],min_sessions=2)["invalid_count"],1)
    def test_short_history_blocked(self):
        self.write([self.row("2022-01-03","false")])
        x=evaluate_verified_exports([self.p],min_sessions=2)
        self.assertEqual(x["eligible_symbols"],[])
    def test_bad_raw_flag_rejected(self):
        self.write([self.row("2022-01-03","unknown")])
        self.assertEqual(evaluate_verified_exports([self.p],min_sessions=2)["invalid_count"],1)
if __name__=="__main__":unittest.main()
