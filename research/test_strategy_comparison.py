import csv
import tempfile
import unittest
from pathlib import Path
from strategy_comparison import compare_csv, evaluate, Trade
from datetime import date

FIELDS = ["strategy","symbol","entry_date","exit_date","entry_price","exit_price","status","adjusted","universe_id"]

class StrategyComparisonTests(unittest.TestCase):
    def write(self, rows):
        f = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="")
        with f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
        self.addCleanup(lambda: Path(f.name).unlink(missing_ok=True))
        return f.name

    def row(self, **kwargs):
        r = dict(strategy="RSI30",symbol="ABC",entry_date="2026-01-01",
                 exit_date="2026-02-01",entry_price="100",exit_price="110",
                 status="CLOSED",adjusted="true",universe_id="NSE_EOD_V1")
        r.update(kwargs)
        return r

    def test_costs_and_losses(self):
        result = compare_csv(self.write([self.row(),self.row(exit_price="90")]),round_trip_cost_pct=1)
        m = result["strategies"]["RSI30"]
        self.assertEqual(m["win_rate_pct"], 50)
        self.assertEqual(m["average_net_return_pct"], -1)
    def test_open_not_win(self):
        result = compare_csv(self.write([self.row(status="OPEN",exit_date="",exit_price="")]))
        self.assertIsNone(result["strategies"]["RSI30"]["win_rate_pct"])
    def test_unadjusted_quarantined(self):
        self.assertFalse(compare_csv(self.write([self.row(adjusted="false")]))["eligible"])
    def test_mixed_universe_rejected(self):
        result = compare_csv(self.write([self.row(),self.row(strategy="RSI35",universe_id="OTHER")]))
        self.assertEqual(result["reason"], "MIXED_UNIVERSE")
    def test_negative_cost_rejected(self):
        with self.assertRaises(ValueError):
            evaluate([], round_trip_cost_pct=-1)
    def test_missing_columns(self):
        f = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False)
        with f:
            f.write("strategy,symbol\nRSI30,ABC\n")
        self.addCleanup(lambda: Path(f.name).unlink(missing_ok=True))
        with self.assertRaises(ValueError):
            compare_csv(f.name)
    def test_closed_missing_exit(self):
        with self.assertRaises(ValueError):
            compare_csv(self.write([self.row(exit_price="")]))
    def test_no_losses_no_infinite_factor(self):
        m = compare_csv(self.write([self.row()]))["strategies"]["RSI30"]
        self.assertIsNone(m["profit_factor"])
        self.assertTrue(m["sample_warning"])

if __name__ == "__main__":
    unittest.main()
