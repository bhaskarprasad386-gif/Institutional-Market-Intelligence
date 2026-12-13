import unittest
from scripts.nse.positional_corporate_actions import load_actions,reconcile,adjusted_path,summarize,signal_window,structure_diagnostics

class CorporateActionTests(unittest.TestCase):
    def test_official_ledger(self):
        a=load_actions()
        self.assertEqual(len(a),12)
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

    def test_signal_window_no_future_action_and_current_price_unchanged(self):
        rows=[dict(close=100,open=99,high=102,low=98,volume=5),dict(close=51,open=50,high=52,low=49,volume=10)]
        adjusted,applied=signal_window("BPCL",["2024-06-20","2024-06-21"],rows,load_actions())
        self.assertEqual(adjusted[0]["close"],50)
        self.assertEqual(adjusted[0]["high"],51)
        self.assertEqual(adjusted[0]["volume"],5)
        self.assertEqual(adjusted[-1],rows[-1])
        self.assertEqual(rows[0]["close"],100)
        self.assertEqual(applied,["2024-06-21"])
        self.assertEqual(signal_window("BPCL",["2024-06-20"],rows[:1],load_actions()),(rows[:1],[]))
    def test_signal_window_multiple_factors_and_missing_row(self):
        a={("A","2025-01-02"):dict(factor=2,published_date="2024-12-31"),("A","2025-01-03"):dict(factor=3,published_date="2024-12-31")}
        rows=[{"close":600},None,{"close":100}]
        adjusted,applied=signal_window("A",["2025-01-01","2025-01-02","2025-01-03"],rows,a)
        self.assertEqual(adjusted,[{"close":100},None,{"close":100}])
        self.assertEqual(len(applied),2)
    def test_structure_geometry_recovers_split_window(self):
        from datetime import date,timedelta
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(61)]
        ex=days[30]
        a={("A",ex):dict(factor=2,published_date=days[20])}
        cash=[{"A":{"close":(100+i%7)*(2 if i<30 else 1)}} for i in range(61)]
        x=structure_diagnostics(days,cash,[{"A":{}} for _ in days],a)
        self.assertEqual(x["counts"]["affected_stock_days"],1)
        self.assertEqual(x["counts"]["raw_geometry_available"],0)
        self.assertEqual(x["counts"]["adjusted_geometry_available"],1)
        self.assertEqual(x["counts"]["new_geometry_available"],1)
        self.assertFalse(x["production_certified"])

    def test_simultaneous_split_and_bonus_factor(self):
        a=load_actions()
        e=a[("BAJFINANCE","2025-06-16")]
        self.assertEqual(e["factor"],10)
        self.assertEqual(e["components"],{"split_factor":2,"bonus_factor":5})
        event=dict(symbol="BAJFINANCE",date="2025-06-16",previous_date="2025-06-13",previous_close=9331,close=938)
        x,accepted=reconcile([event],a)
        self.assertEqual(x["matched"],1)
        self.assertAlmostEqual(x["events"][0]["adjusted_change_pct"],100*(9380/9331-1))
        self.assertEqual(adjusted_path("BAJFINANCE",["2025-06-13","2025-06-16"],[9331,938],accepted)[0],[9331,9380])
    def test_combined_factor_mismatch_rejected(self):
        import json,tempfile
        from pathlib import Path
        e=dict(load_actions()[("BAJFINANCE","2025-06-16")],factor=5)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"ledger.json"
            p.write_text(json.dumps({"schema_version":1,"records":[e]}))
            with self.assertRaises(ValueError):load_actions(p)
