import unittest
from datetime import date,timedelta
from scripts.nse.positional_portfolio import simulate

def dates(n=18):
    return [(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(n)]
def prices(days,symbols=("A",),price=100):
    return [{s:{"close":price} for s in symbols} for _ in days]
def signals(days,*symbols):
    return [{"symbol":s,"signal_date":days[0]} for s in symbols]

class PortfolioTests(unittest.TestCase):
    def test_cash_accounting_and_next_close_costs(self):
        d=dates();p=prices(d)
        r=simulate(d,p,signals(d,"A"),initial=1000,max_slots=1,sector_slots=1,holding=10,cost_pct=.3)
        self.assertEqual(r["status"],"RESEARCH_EVALUATED")
        self.assertEqual(r["completed_trades"],1)
        self.assertAlmostEqual(r["final_equity"],1000*(1-.0015)/(1+.0015))
        self.assertAlmostEqual(r["maximum_drawdown_pct"],100*(1-r["final_equity"]/1000))
        self.assertEqual(r["exit_reasons"],{"TIME_CLOSE":1})
    def test_stop_executes_next_close_not_threshold(self):
        d=dates();p=prices(d)
        p[2]["A"]["close"]=97;p[3]["A"]["close"]=90
        r=simulate(d,p,signals(d,"A"),initial=1000,max_slots=1,sector_slots=1,cost_pct=0)
        self.assertAlmostEqual(r["net_return_pct"],-10)
        self.assertAlmostEqual(r["maximum_drawdown_pct"],10)
        self.assertEqual(r["exit_reasons"],{"STOP_DECISION_NEXT_CLOSE":1})
    def test_unknown_sector_cap_and_no_future_selection(self):
        d=dates();p=prices(d,("A","B","C"))
        for row in p[2:]:row["C"]["close"]=150
        r=simulate(d,p,signals(d,"C","B","A"),max_slots=3,sector_slots=2,cost_pct=0)
        self.assertEqual(r["counts"]["entries"],2)
        self.assertEqual(r["counts"]["unknown_sector_entries"],2)
        self.assertEqual(r["counts"]["sector_slot_veto"],1)
        self.assertAlmostEqual(r["net_return_pct"],0)
    def test_missing_active_mark_censors(self):
        d=dates();p=prices(d);p[3]={}
        r=simulate(d,p,signals(d,"A"))
        self.assertEqual(r["status"],"CENSORED")
        self.assertEqual(r["censor"]["reason"],"MISSING_ACTIVE_MARK")
        self.assertIsNone(r["maximum_drawdown_pct"])
        self.assertIsNone(r["net_return_pct"])
    def test_missing_selected_entry_not_filtered_by_future(self):
        d=dates();p=prices(d,("A","B"));p[1].pop("A")
        r=simulate(d,p,signals(d,"A","B"),max_slots=1,sector_slots=1)
        self.assertEqual(r["censor"]["reason"],"MISSING_SELECTED_ENTRY")
        self.assertEqual(r["censor"]["symbol"],"A")
        self.assertEqual(r["completed_trades"],0)
    def test_verified_split_preserves_equity_and_unresolved_censors(self):
        d=dates();p=prices(d)
        for row in p[4:]:row["A"]["close"]=50
        r=simulate(d,p,signals(d,"A"),max_slots=1,sector_slots=1,cost_pct=0,
            actions={("A",d[4]):{"factor":2}},discontinuities=[("A",d[4])])
        self.assertAlmostEqual(r["net_return_pct"],0)
        self.assertAlmostEqual(r["maximum_drawdown_pct"],0)
        r=simulate(d,p,signals(d,"A"),discontinuities=[("A",d[4])])
        self.assertEqual(r["censor"]["reason"],"UNRESOLVED_CORPORATE_ACTION")
    def test_no_trades_or_open_positions_not_certified(self):
        d=dates();p=prices(d)
        r=simulate(d,p,[])
        self.assertEqual(r["status"],"NO_TRADES")
        self.assertIsNone(r["net_return_pct"])
        r=simulate(d[:3],p[:3],signals(d,"A"))
        self.assertEqual(r["status"],"OPEN_AT_END")
        self.assertIsNone(r["final_equity"])
        self.assertFalse(r["production_certified"])
