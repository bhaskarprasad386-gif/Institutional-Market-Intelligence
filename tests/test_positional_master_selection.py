import unittest
from scripts.nse.positional_master_selection import build
from scripts.nse.positional_portfolio_stress import stress
from scripts.nse.positional_portfolio import simulate

NOW="2026-12-11T14:00:00Z"
def fixture():
    g=dict(source="OHLC_PIVOTS",reference=100,invalidation=98,resistance=107,max_entry=101,risk_pct=2)
    s=dict(market_date="2026-12-11",membership_key="k",membership_mode="OBSERVED",
        rotation_persistence={"TECH":{"state":"EARLY_ROTATION_WATCH"}},
        breakout_quality={"TECH":{"A":{"status":"PASS"}}},
        sectors={"TECH":{"symbols":["A"]}},stock_ranking={"TECH":[dict(symbol="A",rank=1,status="RESEARCH_ELIGIBLE",geometry=g)]})
    t=dict(market_date=s["market_date"],membership_key="k",options_matched=True,
        sectors={"TECH":[dict(symbol="A",status="ROLLOVER_OPTIONS_RESEARCH_WATCH")]})
    f=dict(market_date=s["market_date"],membership_key="k",asof=NOW,status="RESEARCH_ONLY",
        sectors={"TECH":[dict(symbol="A",status="MULTI_LAYER_RESEARCH_WATCH")]})
    return s,t,f
class MasterSelectionTests(unittest.TestCase):
    def test_complete_technical_watch_is_not_production_eligible(self):
        r=build(*fixture(),NOW)
        a=r["sectors"]["TECH"][0]
        self.assertEqual(a["status"],"MASTER_RESEARCH_WATCH")
        self.assertFalse(a["production_eligible"])
        self.assertEqual(a["ownership_status"],"PRIVATE_OVERLAY_REQUIRED")
    def test_unmatched_or_conflicting_sources(self):
        s,t,f=fixture();t["membership_key"]="different"
        self.assertEqual(build(s,t,f,NOW)["status"],"UNMATCHED_EOD_BUNDLE")
        s,t,f=fixture();t["sectors"]["TECH"][0]["status"]="OPTIONS_CONFLICT"
        self.assertEqual(build(s,t,f,NOW)["sectors"]["TECH"][0]["status"],"CONFLICT")
    def test_close_proxy_and_cost_stress(self):
        s,t,f=fixture();g=s["stock_ranking"]["TECH"][0]["geometry"]
        g["source"]="CLOSE_PIVOT_PROXY"
        self.assertIn("OHLC_GEOMETRY_REQUIRED",build(s,t,f,NOW)["sectors"]["TECH"][0]["reasons"])
        g.update(source="OHLC_PIVOTS",resistance=105.3)
        self.assertIn("COST_STRESS_GEOMETRY_UNCONFIRMED",build(s,t,f,NOW)["sectors"]["TECH"][0]["reasons"])
    def test_duplicate_evidence_cannot_qualify(self):
        s,t,f=fixture();t["sectors"]["TECH"]*=2
        self.assertEqual(build(s,t,f,NOW)["sectors"]["TECH"][0]["status"],"WATCH_ONLY")
    def test_sector_exhaustion_and_missing_persistence(self):
        s,t,f=fixture()
        s["rotation_persistence"]["TECH"]["state"]="EXHAUSTION_WATCH"
        a=build(s,t,f,NOW)["sectors"]["TECH"][0]
        self.assertIn("SECTOR_LEADERSHIP_EXHAUSTION",a["reasons"])
        self.assertEqual(a["status"],"WATCH_ONLY")
        s.pop("rotation_persistence")
        a=build(s,t,f,NOW)["sectors"]["TECH"][0]
        self.assertIn("SECTOR_PERSISTENCE_UNCONFIRMED",a["reasons"])
    def test_breakout_quality_required(self):
        s,t,f=fixture()
        for status in ("MISSING_EVIDENCE","REJECTED","NO_ACCUMULATION_SETUP"):
            s["breakout_quality"]["TECH"]["A"]["status"]=status
            a=build(s,t,f,NOW)["sectors"]["TECH"][0]
            self.assertEqual(a["status"],"WATCH_ONLY")
            self.assertIn("BREAKOUT_QUALITY_"+status,a["reasons"])
        s.pop("breakout_quality")
        self.assertIn("BREAKOUT_QUALITY_MISSING",build(s,t,f,NOW)["sectors"]["TECH"][0]["reasons"])
class StressTests(unittest.TestCase):
    def test_fixed_costs_and_cash_accounting(self):
        from datetime import date,timedelta
        days=[(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(20)]
        cash=[{"A":{"close":100+i*.1}} for i in range(20)]
        sig=[dict(symbol="A",signal_date=days[0])]
        args=dict(max_slots=1,sector_slots=1,holding=10)
        base=simulate(days,cash,sig,cost_pct=.3,**args)
        a=stress(days,cash,sig,base,**args)
        self.assertTrue(a["all_evaluated"])
        self.assertGreater(a["scenarios"]["0.3"]["net_return_pct"],a["scenarios"]["1.0"]["net_return_pct"])
        self.assertFalse(a["production_certified"])
    def test_no_trades_does_not_become_zero_return(self):
        d=["2026-01-01"];cash=[{}];b=simulate(d,cash,[])
        a=stress(d,cash,[],b)
        self.assertFalse(a["all_evaluated"])
        self.assertIsNone(a["worst_net_return_pct"])
