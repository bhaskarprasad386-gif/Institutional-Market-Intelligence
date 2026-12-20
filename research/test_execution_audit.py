import unittest
from execution_audit import Bar, simulate_long

class ExecutionAuditTests(unittest.TestCase):
    def test_stop_wins_collision(self):
        t = simulate_long([Bar(100, 125, 85, 105)], stop_pct=10, target_pct=20)
        self.assertEqual((t.status, t.exit_price), ("STOP", 90))
    def test_gap_down_fills_at_open(self):
        t = simulate_long([Bar(100, 101, 99, 100), Bar(80, 85, 75, 82)], stop_pct=10, target_pct=20)
        self.assertEqual((t.status, t.exit_price), ("STOP_GAP", 80))
    def test_target_then_no_later_loss(self):
        t = simulate_long([Bar(100, 121, 99, 120), Bar(80, 90, 70, 85)], stop_pct=10, target_pct=20)
        self.assertEqual((t.status, t.exit_bar), ("TARGET", 0))
    def test_costs(self):
        t = simulate_long([Bar(100, 111, 99, 110)], stop_pct=10, target_pct=10, round_trip_cost_pct=1)
        self.assertAlmostEqual(t.net_pct, 9)
    def test_time_exit_at_full_horizon(self):
        t = simulate_long([Bar(100, 102, 98, 101), Bar(101, 103, 100, 102)],
                          stop_pct=10, target_pct=20, max_bars=2, round_trip_cost_pct=0.5)
        self.assertEqual((t.status, t.exit_bar, t.exit_price), ("TIME_EXIT", 1, 102))
        self.assertAlmostEqual(t.net_pct, 1.5)
    def test_incomplete_horizon_remains_censored(self):
        t = simulate_long([Bar(100, 102, 98, 101)],
                          stop_pct=10, target_pct=20, max_bars=2)
        self.assertEqual(t.status, "OPEN_CENSORED")
    def test_unresolved(self):
        t = simulate_long([Bar(100, 102, 98, 101)], stop_pct=10, target_pct=20)
        self.assertEqual(t.status, "OPEN_CENSORED")
        self.assertIsNone(t.net_pct)

if __name__ == "__main__":
    unittest.main()
