import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from positional_rsi import adjusted_rows, completed_week_dates, crossing_levels, relative_strength, short_covering, wilder, evaluate

class PositionalTest(unittest.TestCase):
    def test_wilder_and_crossing(self):
        self.assertEqual(wilder(list(range(1,17))),[100.0,100.0])
        self.assertEqual(wilder([10]*15),[50.0])
        self.assertEqual(crossing_levels(30,29.999),[30])
        self.assertEqual(crossing_levels(29,28),[])
    def test_incomplete_week(self):
        s=["2026-12-10","2026-12-11","2026-12-14","2026-12-18"]
        self.assertEqual(completed_week_dates(s,"2026-12-15"),["2026-12-11"])
    def test_split_asof_and_reset(self):
        rows=[{"tradeDate":"2025-01-01","closePrice":100},{"tradeDate":"2025-01-02","closePrice":50}]
        a=[{"date":"2025-01-02","kind":"SPLIT","priceFactor":.5}]
        self.assertEqual([r["close"] for r in adjusted_rows(rows,a,"2025-01-02")],[50,50])
        self.assertEqual(adjusted_rows(rows,a,"2025-01-01")[0]["close"],100)
        self.assertEqual(len(adjusted_rows(rows,[{"date":"2025-01-02","kind":"RESET"}],"2025-01-02")),1)
    def test_relative_strength_alignment(self):
        s=["2025-01-01","2025-01-02","2025-01-03"]
        a=dict(zip(s,[100,110,120]));b=dict(zip(s,[100,105,110]))
        self.assertAlmostEqual(relative_strength(a,b,s,s[-1],2),100/11)
        del a[s[1]]
        self.assertIsNone(relative_strength(a,b,s,s[-1],2))
    def test_relative_strength_declining_benchmark(self):
        days = ["2025-01-01", "2025-01-02"]
        sector = dict(zip(days, [200, 180]))
        benchmark = dict(zip(days, [100, 80]))
        self.assertAlmostEqual(relative_strength(sector, benchmark, days, days[-1], 1), 12.5)
        self.assertEqual(relative_strength(sector, sector, days, days[-1], 1), 0)
        self.assertAlmostEqual(relative_strength(benchmark, sector, days, days[-1], 1), -100/9)

    def test_contract_switch_rejected(self):
        a={"symbol":"X","tradeDate":"2025-01-02","expiryDate":"2025-01-30","instrumentType":"STF","futuresClose":101,"openInterest":90,"lotSize":10}
        b={**a,"tradeDate":"2025-01-01","futuresClose":100,"openInterest":100}
        self.assertTrue(short_covering([a],[b],"X",a["tradeDate"],b["tradeDate"]))
        self.assertFalse(short_covering([a],[{**b,"expiryDate":"2025-02-27"}],"X",a["tradeDate"],b["tradeDate"]))
        self.assertFalse(short_covering([a],[{**b,"lotSize":20}],"X",a["tradeDate"],b["tradeDate"]))
    def test_missing_review_blocks(self):
        self.assertEqual(evaluate({"symbol":"X"},[],[],{},None,"2026-12-11",{})["status"],"BLOCKED")

if __name__=="__main__":
    unittest.main()
