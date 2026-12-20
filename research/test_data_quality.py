import unittest
from data_quality import validate_eod

def row(day, close=100):
    return {"date":day,"open":close,"high":close,"low":close,
            "close":close,"benchmark_close":100}

class DataQualityTests(unittest.TestCase):
    def validate(self, rows, **kwargs):
        return validate_eod(rows,adjusted=True,adjustment_source="NSE adjusted",
                            benchmark_source="NSE index",min_sessions=1,**kwargs)
    def test_valid(self):
        self.assertTrue(self.validate([row("2026-01-01")]).eligible)
    def test_duplicate(self):
        x=self.validate([row("2026-01-01"),row("2026-01-01")])
        self.assertFalse(x.eligible)
    def test_nan_rejected(self):
        self.assertFalse(self.validate([row("2026-01-01",float("nan"))]).eligible)
    def test_bad_ohlc(self):
        x=row("2026-01-01");x["low"]=120
        self.assertFalse(self.validate([x]).eligible)
    def test_missing_adjustment(self):
        self.assertFalse(validate_eod([row("2026-01-01")],adjusted=False,
            adjustment_source="",benchmark_source="NSE",min_sessions=1).eligible)
    def test_gap_warns(self):
        x=self.validate([row("2026-01-01"),row("2026-02-01")])
        self.assertTrue(x.eligible)
        self.assertTrue(x.warnings)
    def test_missing_benchmark(self):
        self.assertFalse(validate_eod([row("2026-01-01")],adjusted=True,
            adjustment_source="NSE",benchmark_source="",min_sessions=1).eligible)

if __name__ == "__main__":
    unittest.main()
