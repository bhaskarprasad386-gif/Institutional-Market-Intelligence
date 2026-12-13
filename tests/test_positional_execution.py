import unittest
from scripts.nse.positional_execution import simulate, bar_valid


def bar(o=100,h=101,l=99,c=100.5):
    return dict(open=o,high=h,low=l,close=c)


class PositionalExecutionTests(unittest.TestCase):
    def test_gap_veto(self):
        self.assertEqual(simulate(100,[bar(103,104,102,103)]*15)["status"],"gap_veto")

    def test_missing_ohlc_never_fabricated(self):
        self.assertEqual(simulate(100,[{"close":100}]*15)["status"],"missing_ohlc")

    def test_both_barriers_stop_first(self):
        r=simulate(100,[bar(100,105,97,101)]+[bar()]*14)
        self.assertEqual(r["exit_reason"],"stop_first_ambiguous")
        self.assertTrue(r["ambiguous_bar"])
        self.assertAlmostEqual(r["net_return"],-2.3)

    def test_gap_stop_fills_at_open_not_stop(self):
        r=simulate(100,[bar(),bar(95,97,94,96)]+[bar()]*13)
        self.assertEqual(r["exit_reason"],"gap_stop")
        self.assertAlmostEqual(r["net_return"],-5.3)

    def test_gap_target_conservative(self):
        r=simulate(100,[bar(),bar(106,108,105,107)]+[bar()]*13)
        self.assertEqual(r["exit_reason"],"gap_target_conservative")
        self.assertAlmostEqual(r["net_return"],3.7)

    def test_early_failure_only_exits_next_open(self):
        r=simulate(100,[bar(c=99.8)]*3+[bar(99.5,101,99,100)]+[bar()]*11)
        self.assertEqual(r["exit_day"],4)
        self.assertEqual(r["exit_reason"],"early_failure_open")
        self.assertAlmostEqual(r["net_return"],-.8)

    def test_time_exit_15th_session(self):
        r=simulate(100,[bar()]*15)
        self.assertEqual(r["exit_day"],15)
        self.assertEqual(r["exit_reason"],"time_close")
        self.assertAlmostEqual(r["net_return"],.2)

    def test_invalid_bar_rejected(self):
        self.assertFalse(bar_valid(bar(100,99,98,100)))

    def test_missing_later_bar_censors_only_open_trade(self):
        r=simulate(100,[bar(),None]+[bar()]*13)
        self.assertEqual(r["status"],"missing_ohlc")
        self.assertTrue(r["entry_observed"])
        r=simulate(100,[bar(100,105,99,104),None]+[bar()]*13)
        self.assertEqual(r["exit_reason"],"target")
