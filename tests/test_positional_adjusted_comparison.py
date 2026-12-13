import unittest
from unittest.mock import patch
from datetime import date,timedelta
from scripts.nse.positional_adjusted_comparison import eligibility,outcome,compare

class AdjustedComparisonTests(unittest.TestCase):
    def test_forward_split_preserves_economic_price_and_original_data(self):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(16)]
        a={("A",days[2]):{"factor":2}}
        raw=[100,102]+[52]*14
        x=outcome("A",days,raw,a,.3)
        self.assertAlmostEqual(x["net15"],3.7)
        self.assertAlmostEqual(x["raw_net15"],-48.3)
        self.assertEqual(x["mae3"],0)
        self.assertEqual(x["actions_applied"],1)
        self.assertFalse(x["unresolved_jump"])
        self.assertEqual(raw[2],52)
        self.assertTrue(outcome("A",days,raw,{},.3)["unresolved_jump"])
    def test_missing_forward_path_is_censored(self):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(16)]
        self.assertIsNone(outcome("A",days,[100]*15+[None],{},.3))
    def test_eligibility_requires_positioning_and_history(self):
        self.assertIsNone(eligibility([{"close":100}]*61,None,.3))
        self.assertIsNone(eligibility([{"close":100}]*60,{"oi_change5_pct":3},.3))
    @patch("scripts.nse.positional_adjusted_comparison.futures_features",return_value={"oi_change5_pct":3,"oi_positive_days":4})
    @patch("scripts.nse.positional_adjusted_comparison.eligibility")
    def test_paired_arms_identical_without_actions(self,gate,ff):
        gate.return_value={"reference":100,"invalidation":99,"max_entry":101,"resistance":105}
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(180)]
        cash=[{"A":{"close":100}} for _ in days]
        f=[{"A":{}} for _ in days]
        report=compare(days,cash,f,{},[])
        self.assertFalse(report["production_certified"])
        for s in report["splits"].values():
            self.assertEqual(s["arms"]["RAW_FEATURES"],s["arms"]["ADJUSTED_FEATURES"])
            self.assertEqual(s["signal_difference"].get("adjusted_only",0),0)
    @patch("scripts.nse.positional_adjusted_comparison.futures_features",return_value={"oi_change5_pct":3,"oi_positive_days":4})
    @patch("scripts.nse.positional_adjusted_comparison.eligibility")
    def test_corporate_action_boundary_blocks_only_known_past(self,gate,ff):
        gate.return_value={"reference":100,"invalidation":99,"max_entry":101,"resistance":105}
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(180)]
        cash=[{"A":{"close":100}} for _ in days]
        f=[{"A":{}} for _ in days]
        baseline=compare(days,cash,f,{},[])
        guarded=compare(days,cash,f,{},[{"symbol":"A","date":days[65]}])
        b=baseline["splits"]["development"]["arms"]["RAW_FEATURES"]["counts"]["eligible"]
        g=guarded["splits"]["development"]["arms"]["RAW_FEATURES"]["counts"]["eligible"]
        self.assertEqual(b-g,5)

    @patch("scripts.nse.positional_adjusted_comparison.futures_features",return_value={"oi_change5_pct":3,"oi_positive_days":4})
    @patch("scripts.nse.positional_adjusted_comparison.eligibility")
    def test_conditional_entry_rejects_chase_before_outcomes(self,gate,ff):
        gate.return_value={"reference":100,"invalidation":99,"max_entry":101,"resistance":105}
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(180)]
        cash=[{"A":{"close":105}} for _ in days]
        f=[{"A":{}} for _ in days]
        report=compare(days,cash,f,{},[])
        for s in report["splits"].values():
            a=s["conditional_entry_arms"]["RAW_FEATURES"]
            self.assertEqual(a["completed"],0)
            self.assertGreater(a["counts"]["entry_CHASE"],0)
            self.assertIsNone(a["net15"])
            self.assertGreater(s["arms"]["RAW_FEATURES"]["completed"],0)
    @patch("scripts.nse.positional_adjusted_comparison.futures_features",return_value={"oi_change5_pct":3,"oi_positive_days":4})
    @patch("scripts.nse.positional_adjusted_comparison.eligibility")
    def test_conditional_entry_keeps_losing_outcome(self,gate,ff):
        gate.return_value={"reference":100,"invalidation":99,"max_entry":101,"resistance":105}
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(180)]
        cash=[{"A":{"close":100}} for _ in days]
        cash[76]["A"]["close"]=95
        report=compare(days,cash,[{"A":{}} for _ in days],{},[])
        a=report["splits"]["development"]["conditional_entry_arms"]["RAW_FEATURES"]
        self.assertGreater(a["completed"],0)
        self.assertLess(a["net15"],0)

    def test_first_event_is_ordered_and_cost_independent(self):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(16)]
        x=outcome("A",days,[100,97,104]+[105]*13,{},.3)
        self.assertEqual(x["first_event"],"ADVERSE_FIRST")
        self.assertEqual(x["first_adverse_session"],1)
        self.assertEqual(x["first_favorable_session"],2)
        self.assertFalse(x["favorable_first_within3"])
        y=outcome("A",days,[100,103,97]+[100]*13,{},.3)
        self.assertEqual(y["first_event"],"FAVORABLE_FIRST")
        self.assertTrue(y["favorable_first_within3"])
    def test_first_rejection_counts(self):
        from collections import Counter
        c=Counter()
        self.assertIsNone(eligibility([],None,.3,c))
        self.assertEqual(c,{"MISSING_HISTORY_OR_POSITIONING":1})
        rows=[{"close":100,"volume":100,"delivery":40}]*61
        self.assertIsNone(eligibility(rows,{"oi_change5_pct":3,"oi_positive_days":4},.3,c))
        self.assertEqual(c["DELIVERY_UNCONFIRMED"],1)
    @patch("scripts.nse.positional_adjusted_comparison.futures_features",return_value=None)
    def test_prefilter_counts_conserve_examined_population(self,ff):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(180)]
        report=compare(days,[{"A":{"close":100}} for _ in days],[{"A":{}} for _ in days],{},[])
        for split in report["splits"].values():
            c=split["prefilter_counts"]
            self.assertEqual(c["examined"],c["oi_history_unavailable"])
            self.assertEqual(split["conditional_entry_arms"]["ADJUSTED_FEATURES"]["observations"],[])
