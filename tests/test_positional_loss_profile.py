"""Exit-specific loss and recovery regression tests."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "nse"))
from fresh_positional_backtest import ENGINES, summarize
from positional_trade_ledger import path_metrics
from replay_positional_parity import key


def path(prices, actions=(), cutoff="2026-07-02"):
    rows = [(f"2026-01-{i:02d}", {"closePrice": close, "highPrice": high, "lowPrice": low})
            for i, (close, high, low) in enumerate(prices, 2)]
    return path_metrics(rows, "2026-01-02", 100, actions, "2026-07-02", cutoff)


def report(*paths):
    rows = {key(ENGINES[0], "X", f"2025-12-{i:02d}", "2026-01-01", 30): {"sixMonths": h}
            for i, h in enumerate(paths, 1)}
    return summarize(rows, "2026-07-02")[ENGINES[0]]["horizons"]["sixMonths"]


class LossProfileTests(unittest.TestCase):
    def test_freeze_each_target_at_its_own_close(self):
        h = path([(95, 102, 90), (111, 115, 94), (60, 112, 50), (120, 125, 59)])
        t = h["targets"]
        self.assertAlmostEqual(t["10"]["worstCloseLossPct"], -5)
        self.assertAlmostEqual(t["10"]["worstIntradayLossPct"], -10)
        self.assertEqual(t["10"]["riskThrough"], "2026-01-03")
        self.assertAlmostEqual(t["20"]["worstCloseLossPct"], -40)
        self.assertAlmostEqual(t["20"]["worstIntradayLossPct"], -50)
        self.assertEqual(t["30"]["status"], "NOT_HIT")
        p = report(h)
        self.assertEqual(p["10"]["matureLossProfile"]["winsAfterLosingClose"], 1)
        self.assertAlmostEqual(p["10"]["matureLossProfile"]["worstExitReturnPct"], 11)
        self.assertEqual(p["30"]["matureLossProfile"]["negativeExits"], 0)

    def test_previous_cost_touch_is_not_recovery(self):
        h = path([(101, 102, 99), (102, 103, 100), (90, 110, 89), (95, 101, 90)])
        self.assertIsNotNone(h["firstLaterHighAtCost"])
        self.assertIsNone(h["targets"]["10"]["firstCloseRecovery"])
        p = report(h)["10"]["matureLossProfile"]
        self.assertEqual(p["recoveredAtCloseAfterLoss"], 0)
        self.assertEqual(p["negativeExitPct"], 100)
        self.assertAlmostEqual(p["medianNegativeExitPct"], -5)

    def test_split_normalized_recovery(self):
        h = path([(90, 105, 85), (50, 51, 49)],
                 [{"date": "2026-01-03", "kind": "SPLIT", "priceFactor": .5}])
        t = h["targets"]["20"]
        self.assertEqual(t["firstLosingClose"], "2026-01-02")
        self.assertEqual(t["firstCloseRecovery"], "2026-01-03")
        self.assertAlmostEqual(t["worstIntradayLossPct"], -15)
        self.assertEqual(report(h)["20"]["matureLossProfile"]["negativeExits"], 0)

    def test_missing_low_after_hit_affects_only_open_targets(self):
        h = path([(111, 112, 99), (93, 100, None)])
        p = report(h)
        self.assertEqual(p["10"]["matureLossProfile"]["intradayPathsObserved"], 1)
        self.assertIsNone(p["20"]["matureLossProfile"]["worstIntradayLossPct"])
        self.assertEqual(p["20"]["matureLossProfile"]["negativeExits"], 1)

    def test_impossible_entry_range_has_unknown_intraday_loss(self):
        h = path([(90, 91, 89)])
        self.assertIsNone(h["targets"]["10"]["worstIntradayLossPct"])

    def test_no_future_loss_or_mature_estimate_before_cutoff(self):
        h = path([(111, 112, 100), (70, 111, 60)], cutoff="2026-01-02")
        self.assertEqual(h["targets"]["10"]["worstCloseLossPct"], 0)
        self.assertEqual(h["targets"]["20"]["status"], "PENDING")
        rows = {key(ENGINES[0], "X", "2025-12-30", "2026-01-01", 30): {"sixMonths": h}}
        t = summarize(rows, "2026-01-02")[ENGINES[0]]["horizons"]["sixMonths"]["10"]
        self.assertIsNone(t["matureLossProfile"]["negativeExitPct"])

    def test_duplicate_entries_and_conflicts(self):
        h = path([(90, 101, 88)])
        self.assertEqual(report(h, h)["10"]["matureLossProfile"]["events"], 1)
        t = report(h, path([(111, 112, 100)]))["10"]
        self.assertIn("CONFLICTING_EVENT_OUTCOMES", t["researchReadiness"]["reasons"])
        self.assertEqual(t["matureLossProfile"]["events"], 0)
        self.assertIsNone(t["matureLossProfile"]["negativeExitPct"])
