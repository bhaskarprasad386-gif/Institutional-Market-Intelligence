"""Uncertainty metrics must not disguise tiny backtest samples as certainty."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "nse"))
from fresh_positional_backtest import wilson_lower_pct, summarize
from positional_rsi import TRIPLE_RS_ENGINES
from replay_positional_parity import key

class PositionalRiskStatisticsTests(unittest.TestCase):
    def test_zero_or_invalid_sample_is_unknown(self):
        self.assertIsNone(wilson_lower_pct(0, 0))
        self.assertIsNone(wilson_lower_pct(2, 1))
        self.assertIsNone(wilson_lower_pct(-1, 10))
    def test_perfect_small_sample_not_certainty(self):
        self.assertLess(wilson_lower_pct(8, 8), 70)
        self.assertLess(wilson_lower_pct(8, 8), wilson_lower_pct(80, 80))
        self.assertAlmostEqual(wilson_lower_pct(0, 8), 0, places=8)
    def test_summary_separates_pending_from_decided(self):
        d="2026-01-02"
        engine=TRIPLE_RS_ENGINES[0]
        win={"deadline":"2026-07-02","status":"MATURED","targets":{"10":{"status":"HIT","calendarDays":10}}}
        pending={"deadline":"2027-01-02","status":"PENDING","targets":{"10":{"status":"PENDING"}}}
        obs={key(engine,"A",d,d,30):{"sixMonths":win,"oneYear":pending},
             key(engine,"B",d,d,30):{"sixMonths":pending,"oneYear":pending}}
        metrics=summarize(obs,"2026-12-11")[engine]["horizons"]["sixMonths"]["10"]
        self.assertEqual(metrics["decidedSampleSize"],1)
        self.assertEqual(metrics["pending"],1)
        self.assertEqual(metrics["allSignalHitPct"],50)
        self.assertLess(metrics["decidedWilson95LowerPct"],50)

if __name__=="__main__":
    unittest.main()
