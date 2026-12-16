import csv
import tempfile
import unittest
from pathlib import Path
from backtest_pipeline import run_csv

FIELDS=["date","open","high","low","close","benchmark_close"]

class PipelineTests(unittest.TestCase):
    def write(self, rows):
        f=tempfile.NamedTemporaryFile(mode="w",suffix=".csv",newline="",delete=False)
        with f:
            writer=csv.DictWriter(f,fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        self.addCleanup(lambda:Path(f.name).unlink(missing_ok=True))
        return f.name
    def test_missing_provenance_fails_closed(self):
        f=self.write([dict(date="2026-01-01",open=100,high=100,low=100,close=100,benchmark_close=100)])
        x=run_csv(f,adjustment_source="",benchmark_source="NSE",min_sessions=1)
        self.assertFalse(x["eligible"])
    def test_no_fabricated_win_rate(self):
        f=self.write([dict(date="2026-01-01",open=100,high=100,low=100,close=100,benchmark_close=100)])
        x=run_csv(f,adjustment_source="NSE",benchmark_source="NSE",min_sessions=1)
        self.assertTrue(x["eligible"])
        self.assertEqual(x["signals"],0)
        self.assertIsNone(x["win_rate_pct"])
    def test_invalid_price_rejected(self):
        f=self.write([dict(date="2026-01-01",open=100,high=100,low=0,close=100,benchmark_close=100)])
        x=run_csv(f,adjustment_source="NSE",benchmark_source="NSE",min_sessions=1)
        self.assertFalse(x["eligible"])
    def test_short_history_rejected(self):
        f=self.write([dict(date="2026-01-01",open=100,high=100,low=100,close=100,benchmark_close=100)])
        x=run_csv(f,adjustment_source="NSE",benchmark_source="NSE")
        self.assertFalse(x["eligible"])

if __name__=="__main__":
    unittest.main()
