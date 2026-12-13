import unittest
from scripts.nse.positional_corporate_actions import load_actions,reconcile,adjusted_path,summarize

class CorporateActionTests(unittest.TestCase):
    def test_official_ledger(self):
        a=load_actions()
        self.assertEqual(len(a),4)
        self.assertEqual(a[("DRREDDY","2024-10-28")]["factor"],5)
        self.assertEqual(a[("HINDPETRO","2024-06-21")]["factor"],1.5)
    def test_reconcile_only_verified_identity_and_date(self):
        event=dict(symbol="BPCL",date="2024-06-21",previous_date="2024-06-20",previous_close=626.25,close=307.6,status="UNRECONCILED_DISCONTINUITY")
        x,accepted=reconcile([event,dict(event,symbol="UNKNOWN"),dict(event,date="2024-06-24")],load_actions())
        self.assertEqual((x["matched"],x["remaining"]),(1,2))
        self.assertAlmostEqual(x["events"][0]["adjusted_change_pct"],100*(615.2/626.25-1))
        self.assertEqual(event["status"],"UNRECONCILED_DISCONTINUITY")
        self.assertEqual(len(accepted),1)
    def test_residual_not_silently_removed(self):
        e=dict(symbol="BPCL",date="2024-06-21",previous_date="2024-06-20",previous_close=600,close=200)
        x,a=reconcile([e],load_actions())
        self.assertFalse(a)
        self.assertEqual(x["remaining"],1)
    def test_entry_share_units_and_no_entry_date_adjustment(self):
        a=load_actions()
        raw=[100,51,52]
        x,applied=adjusted_path("BPCL",["2024-06-20","2024-06-21","2024-06-24"],raw,a)
        self.assertEqual(x,[100,102,104])
        self.assertEqual(raw,[100,51,52])
        self.assertEqual(len(applied),1)
        x,applied=adjusted_path("BPCL",["2024-06-21","2024-06-24"],[51,52],a)
        self.assertEqual(x,[51,52])
        self.assertEqual(applied,[])
    def test_missing_and_duplicate_dates(self):
        self.assertEqual(adjusted_path("A",["2024-06-20"],[None],{}),(None,[]))
        with self.assertRaises(ValueError):adjusted_path("A",["2024-06-20"]*2,[100,100],{})
    def test_diagnostics_preserve_raw_and_adjusted(self):
        x=summarize([dict(raw_r15=-49,adjusted_r15=2,action_count=1,adjusted_large_jump=False),dict(raw_r15=1,adjusted_r15=1,action_count=0,adjusted_large_jump=False)])
        self.assertEqual(x["n"],2)
        self.assertEqual(x["affected"],1)
        self.assertEqual(x["raw_mean_net15"],-24)
        self.assertEqual(x["adjusted_mean_net15"],1.5)
