import unittest
from risk_audit import audit_trade, summarize

class RiskAuditTests(unittest.TestCase):
    def test_closed_loss_not_winner(self):
        t = audit_trade(100, [95, 90], exited=True, adjusted=True)
        self.assertAlmostEqual(t.return_pct, -10, places=9)
        self.assertFalse(t.target_10)
        self.assertAlmostEqual(t.max_adverse_pct, -10, places=9)
    def test_open_is_censored(self):
        t = audit_trade(100, [110], exited=False, adjusted=True)
        self.assertIsNone(t.return_pct)
        self.assertEqual(summarize([t])["closed_win_rate_pct"], None)
    def test_unadjusted_excluded(self):
        t = audit_trade(100, [200], exited=True, adjusted=False)
        self.assertEqual(summarize([t])["verified"], 0)
    def test_intraday_path(self):
        t = audit_trade(100, [105], highs=[121], lows=[85], exited=True, adjusted=True)
        self.assertTrue(t.target_20)
        self.assertAlmostEqual(t.max_adverse_pct, -15, places=9)
    def test_bad_ohlc(self):
        with self.assertRaises(ValueError):
            audit_trade(100, [105], highs=[104], lows=[99], exited=True, adjusted=True)

if __name__ == "__main__":
    unittest.main()
