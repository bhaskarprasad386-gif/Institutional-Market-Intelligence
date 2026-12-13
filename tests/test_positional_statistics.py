import unittest
from datetime import date,timedelta
from scripts.nse.positional_statistics import path_quality,stats,gate,walk_forward,quantile


def record(day,last,symbol="A",net=2,early=True):
    return dict(signal_date=day,last_date=last,symbol=symbol,exit_net=net,
        r1=1,r3=1,early_good_first=early,good_first=early,mae3=-.5,mae=-1,
        large_jump=False,exit_reason="target_close")


class StatisticalResearchTests(unittest.TestCase):
    def test_first_adverse_move_disqualifies_early_success(self):
        p=path_quality([-2.1,3,4]+[5]*12)
        self.assertFalse(p["early_good_first"])
        self.assertEqual(p["first_bad_day"],1)
        self.assertEqual(p["first_good_day"],2)

    def test_good_before_bad(self):
        p=path_quality([2.1,-2.1,4]+[0]*12)
        self.assertTrue(p["early_good_first"])
        self.assertEqual(p["mae3"],-2.1)
        self.assertEqual(p["mfe3"],4)

    def test_no_barrier_hit_is_not_success(self):
        self.assertFalse(path_quality([0]*15)["good_first"])

    def test_cost_stress_recomputes_net(self):
        s=stats([record("01","17",net=.1)])
        self.assertAlmostEqual(s["cost_stress"]["0.6"]["mean_net"],-.2)
        self.assertEqual(s["cost_stress"]["0.6"]["win_pct"],0)

    def test_daily_weighting_and_quantile(self):
        rows=[record("01","17",net=3),record("01","17","B",net=3),record("02","18",net=-1)]
        self.assertAlmostEqual(stats(rows)["date_weighted_exit_net"],1)
        self.assertEqual(quantile([0,10],.1),1)

    def test_small_sample_rejected(self):
        self.assertEqual(gate(stats([record("01","17")])),["INSUFFICIENT_TRADES"])

    def test_fold_selection_requires_mature_labels(self):
        days=[(date(2024,1,1)+timedelta(days=i)).isoformat() for i in range(100)]
        history=[record(days[i],days[i+16],str(j)) for i in range(20) for j in range(2)]
        # This apparently profitable variant has only labels maturing after selection.
        future=[record(days[i],days[60],str(j),net=99) for i in range(20) for j in range(2)]
        test=[record(days[45],days[61]),record(days[65],days[81])]
        r=walk_forward(days,{"mature":history+test,"future":future},training=40,step=30)
        self.assertEqual(r["folds"][0]["selected"],"mature")
        self.assertEqual(r["folds"][0]["test"]["n"],1)
        self.assertEqual(r["folds"][0]["train_rejections"]["future"],["INSUFFICIENT_TRADES"])

    def test_no_trade_is_valid(self):
        days=[(date(2024,1,1)+timedelta(days=i)).isoformat() for i in range(100)]
        r=walk_forward(days,{"empty":[]},training=40,step=30)
        self.assertEqual(r["selected_folds"],0)
        self.assertEqual(r["selected_outcomes"]["n"],0)
