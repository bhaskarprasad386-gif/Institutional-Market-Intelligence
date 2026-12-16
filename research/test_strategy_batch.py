import csv
import tempfile
import unittest
from pathlib import Path
from strategy_batch import compare, CONFIGS

class BatchTests(unittest.TestCase):
    def write(self, n=80):
        f=tempfile.NamedTemporaryFile(mode="w",suffix=".csv",newline="",delete=False)
        with f:
            writer=csv.DictWriter(f,fieldnames=["date","open","high","low","close","benchmark_close"])
            writer.writeheader()
            from datetime import date,timedelta
            for i in range(n):
                d=date(2026,1,1)+timedelta(days=i)
                writer.writerow(dict(date=d.isoformat(),open=100,high=100,low=100,
                                     close=100,benchmark_close=100))
        self.addCleanup(lambda:Path(f.name).unlink(missing_ok=True))
        return f.name
    def test_six_configurations(self):
        x=compare(self.write(),adjustment_source="NSE",benchmark_source="NSE")
        self.assertEqual(len(x["configurations"]),6)
        self.assertIsNone(x["winner"])
    def test_no_trades_not_ranked(self):
        x=compare(self.write(),adjustment_source="NSE",benchmark_source="NSE")
        self.assertEqual(x["ranking_eligible"],[])
    def test_missing_provenance_all_fail(self):
        x=compare(self.write(),adjustment_source="",benchmark_source="NSE")
        self.assertTrue(all(not v["eligible"] for v in x["configurations"].values()))
    def test_invalid_cost(self):
        with self.assertRaises(ValueError):
            compare(self.write(),adjustment_source="NSE",benchmark_source="NSE",cost_pct=-1)

if __name__=="__main__":
    unittest.main()
