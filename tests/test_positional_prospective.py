import unittest,tempfile
from pathlib import Path
from datetime import date,timedelta
from scripts.nse.positional_prospective import build,evaluate,capture
from scripts.nse.positional_intelligence_archive import persist,REQUIRED
DAY="2026-01-01";NOW=DAY+"T14:00:00Z";KEY="a"*64
def fixture():
    g=dict(source="OHLC_PIVOTS",reference=100,invalidation=98,resistance=107,max_entry=101)
    sector=dict(market_date=DAY,membership_key=KEY,sectors={"TECH":{"symbols":["A"]}},
        stock_ranking={"TECH":[dict(symbol="A",status="RESEARCH_ELIGIBLE",geometry=g)]})
    cat=dict(master_selection=dict(market_date=DAY,membership_key=KEY,asof=DAY+"T13:00:00Z",status="RESEARCH_ONLY",production_certified=False,
        sectors={"TECH":[dict(symbol="A",status="MASTER_RESEARCH_WATCH")]}))
    manifest=dict(market_date=DAY,status="RESEARCH_READY",observed_at=DAY+"T13:30:00Z",
        hashes={k:"b"*64 for k in (*REQUIRED,"nse-cash-delivery/"+DAY+".json")})
    return sector,cat,manifest
def history():
    days=[(date.fromisoformat(DAY)+timedelta(days=i)).isoformat() for i in range(20)]
    cash=[{"A":{"close":100+i}} for i in range(20)]
    return days,cash
class ProspectiveTests(unittest.TestCase):
    def test_immutable_first_observation_even_empty(self):
        s,c,m=fixture()
        c["master_selection"]["sectors"]["TECH"][0]["status"]="WATCH_ONLY"
        r,status=build(s,c,m,NOW)
        self.assertEqual(status,"READY")
        self.assertEqual(r["candidates"],{})
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            self.assertEqual(persist(p,r),"STORED")
            s,c,m=fixture();r,_=build(s,c,m,NOW)
            self.assertEqual(persist(p,r),"FIRST_OBSERVATION_PRESERVED")
            self.assertEqual(len(list(p.glob("*.json"))),1)
    def test_no_backdated_or_before_close_capture(self):
        s,c,m=fixture()
        self.assertEqual(build(s,c,m,"2026-01-02T14:00:00Z")[1],"UNMATCHED_READINESS")
        self.assertEqual(build(s,c,m,DAY+"T09:00:00Z")[1],"BEFORE_MARKET_CLOSE")
        self.assertEqual(build(s,c,m,DAY+"T13:15:00Z")[1],"OBSERVATION_ORDER_MISMATCH")
    def test_horizons_only_mature_after_entry(self):
        r,_=build(*fixture(),NOW);days,cash=history()
        report=evaluate([r],days,cash,{},[],days[4]+"T14:00:00Z")
        obs=report["observations"][0]
        self.assertEqual(obs["entry_date"],days[1])
        self.assertEqual(obs["horizons"]["3"]["status"],"MATURED")
        self.assertEqual(obs["horizons"]["5"]["status"],"PENDING")
        self.assertAlmostEqual(obs["horizons"]["3"]["net_pct"],100*(104/101-1)-.3)
    def test_before_close_and_future_capture(self):
        r,_=build(*fixture(),NOW);days,cash=history()
        report=evaluate([r],days,cash,{},[],days[2]+"T09:00:00Z")
        self.assertEqual(report["observations"][0]["horizons"]["1"]["status"],"PENDING")
        self.assertEqual(evaluate([r],days,cash,{},[],DAY+"T12:00:00Z")["candidates"],0)
    def test_missing_price_and_unresolved_action_not_zero(self):
        r,_=build(*fixture(),NOW);days,cash=history();cash[3]={}
        x=evaluate([r],days,cash,{},[],days[-1]+"T14:00:00Z")["observations"][0]
        self.assertEqual(x["horizons"]["3"]["status"],"MISSING_PATH")
        days,cash=history()
        x=evaluate([r],days,cash,{},[dict(symbol="A",date=days[3])],days[-1]+"T14:00:00Z")["observations"][0]
        self.assertEqual(x["horizons"]["3"]["status"],"UNRESOLVED_ACTION_OR_JUMP")
    def test_storage_opt_in(self):
        self.assertEqual(capture(Path("/missing"),Path("/missing"),NOW)["status"],"DISABLED_STORAGE_AUTHORIZATION_REQUIRED")

    def test_unmatched_bundle_does_not_freeze_empty_candidate_day(self):
        s,c,m=fixture()
        c["master_selection"]["status"]="UNMATCHED_EOD_BUNDLE"
        c["master_selection"]["sectors"]={}
        record,status=build(s,c,m,NOW)
        self.assertIsNone(record)
        self.assertEqual(status,"MASTER_EVIDENCE_UNCONFIRMED")
