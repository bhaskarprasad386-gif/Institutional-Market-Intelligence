import csv,tempfile,unittest
from pathlib import Path
from annual_nse_calendar_alignment import align_adjusted_stock
class CalendarAlignmentTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        d=Path(t.name);self.s=d/"s.csv";self.b=d/"b.csv"
    def make(self,stock_dates,bench_dates,adjusted="true"):
        with self.s.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["symbol","date","open","high","low","close","adjusted"])
            for d in stock_dates:w.writerow(["ABC",d,100,110,90,105,adjusted])
        with self.b.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["date","close"])
            for d in bench_dates:w.writerow([d,17000])
    def test_complete(self):
        days=["2022-01-03","2022-01-04"]
        self.make(days,days)
        x=align_adjusted_stock(self.s,self.b,symbol="ABC",min_sessions=2)
        self.assertTrue(x["eligible"]);self.assertEqual(x["aligned_sessions"],2)
    def test_missing_stock_blocked(self):
        self.make(["2022-01-03"],["2022-01-03","2022-01-04"])
        x=align_adjusted_stock(self.s,self.b,symbol="ABC",min_sessions=2)
        self.assertIn("BENCHMARK_SESSIONS_WITHOUT_STOCK",x["reasons"])
    def test_missing_benchmark_blocked(self):
        self.make(["2022-01-03","2022-01-04"],["2022-01-03"])
        x=align_adjusted_stock(self.s,self.b,symbol="ABC",min_sessions=2)
        self.assertIn("STOCK_SESSIONS_WITHOUT_BENCHMARK",x["reasons"])
    def test_unadjusted_blocked(self):
        days=["2022-01-03","2022-01-04"]
        self.make(days,days,adjusted="false")
        with self.assertRaises(ValueError):
            align_adjusted_stock(self.s,self.b,symbol="ABC",min_sessions=2)
    def test_no_forward_fill(self):
        self.make(["2022-01-03","2022-01-05"],["2022-01-03","2022-01-04","2022-01-05"])
        x=align_adjusted_stock(self.s,self.b,symbol="ABC",min_sessions=2)
        self.assertEqual(x["aligned_sessions"],2)
        self.assertFalse(x["eligible"])
if __name__=="__main__":unittest.main()
