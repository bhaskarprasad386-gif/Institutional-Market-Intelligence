"""Triple relative-strength engine regression tests; no broker or orders."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "nse"))
from positional_rsi import weekly_engine_matches, RESEARCH_ENGINES
from fresh_positional_backtest import compare_triple_rs
from replay_positional_parity import key
from positional_trade_ledger import register

class TripleRSResearchTests(unittest.TestCase):
    def test_all_three_positive(self):
        got = weekly_engine_matches(37, 29, {"5": 1.0, "20": 0.5, "60": 0.1})
        self.assertIn(("RSI30_RS5_RS20_RS60", 30), got)
        self.assertIn(("RSI35_RS5_RS20_RS60", 35), got)

    def test_missing_or_nonpositive_rs_blocks_triple(self):
        for rs in ({"5": None, "20": 1, "60": 1}, {"5": 1, "20": 0, "60": 1}, {"5": 1, "20": 1, "60": -0.01}):
            got = weekly_engine_matches(37, 29, rs)
            self.assertFalse(any("RS5_RS20_RS60" in name for name, _ in got))

    def test_rs60_missing_blocks_even_with_positive_rs5_rs20(self):
        for value in (None, 0, -0.1):
            rs = {"5": 2, "20": 1, "60": value}
            got = weekly_engine_matches(40, 29, rs)
            self.assertIn(("RSI30_RS5_RS20", 30), got)
            self.assertFalse(any("RS5_RS20_RS60" in name for name, _ in got))

    def test_nonfinite_rsi_and_rs_fail_closed(self):
        valid = {"5": 1.0, "20": 1.0, "60": 1.0}
        for invalid in (float("nan"), float("inf"), float("-inf"), None, True):
            self.assertEqual([], weekly_engine_matches(invalid, 29, valid))
            self.assertEqual([], weekly_engine_matches(40, invalid, valid))
            for window in ("5", "20", "60"):
                rs = dict(valid)
                rs[window] = invalid
                got = weekly_engine_matches(40, 29, rs)
                self.assertFalse(any("RS5_RS20_RS60" in name for name, _ in got))

    def test_crossing_and_registry(self):
        self.assertEqual([], weekly_engine_matches(29, 28, {"5": 1, "20": 1, "60": 1}))
        self.assertEqual([], weekly_engine_matches(36, 35, {"5": 1, "20": 1, "60": 1}))
        self.assertIn("RSI30_RS5_RS20_RS60", RESEARCH_ENGINES)
        self.assertIn("RSI35_RS5_RS20_RS60", RESEARCH_ENGINES)

    def test_forward_ledger_marks_rsi30_triple_experimental(self):
        d = "2026-12-11"
        match = {"strategy": "RSI30_RS5_RS20_RS60",
                 "confirmationDate": d, "signalId": "X:" + d + ":30:triple"}
        previous = {"schemaVersion": 1, "ordersEnabled": False, "entries": {}}
        entries = register(previous, {"marketDate": d,
                                     "rows": [{"symbol": "X", "status": "SETUP", "matches": [match]}]})
        row = entries["X:" + d]
        self.assertEqual(row["experimentalStrategies"], ["RSI30_RS5_RS20_RS60"])
        self.assertIs(row["ordersEnabled"], False)

    def test_replay_cohort_overlap(self):
        d = "2026-01-02"
        obs = {key("RSI30_RS5_RS20_RS60", "X", d, d, 30): {},
               key("RSI35_RS5_RS20_RS60", "X", d, d, 35): {},
               key("RSI35_RS5_RS20_RS60", "Y", d, d, 35): {}}
        report = compare_triple_rs(obs, "2026-12-11")
        self.assertEqual(report["overlapBySymbolSignalConfirmation"],
                         {"shared": 1, "rsi30Only": 0, "rsi35Only": 1})
        self.assertEqual(report["scope"], "EXPERIMENTAL_NOT_LEGACY_PARITY")

if __name__ == "__main__":
    unittest.main()
