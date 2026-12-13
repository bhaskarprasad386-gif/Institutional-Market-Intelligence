import unittest
from scripts.nse.positional_rollover_confluence import post_expiry,overlay

def fixtures():
    days=["2026-11-26","2026-11-27","2026-11-30","2026-12-01"]
    expiry="2026-12-29"
    rows=[dict(expiry=days[0],next_expiry=expiry,contract_oi={expiry:dict(oi=1000,delta=0,lot=100)})]
    for i in range(1,4):
        rows.append(dict(expiry=expiry,next_expiry="2027-01-28",contract_oi={expiry:dict(oi=1000+i*10,delta=10,lot=100)}))
    return days,rows

class RolloverConfluenceTests(unittest.TestCase):
    def test_retained_contract_matures_causally(self):
        days,rows=fixtures()
        self.assertEqual(post_expiry(days[:3],rows[:3])["status"],"MATURING")
        x=post_expiry(days,rows)
        self.assertEqual(x["status"],"RETAINED_OI_PERSISTENT")
        self.assertAlmostEqual(x["retained_oi_change_pct"],3)
        self.assertEqual(x["observations"],3)
    def test_boundary_and_missing_history_fail_closed(self):
        days,rows=fixtures()
        self.assertEqual(post_expiry(days,rows,[days[1]])["status"],"CORPORATE_ACTION_BOUNDARY")
        self.assertEqual(post_expiry(days,[*rows[:-1],None])["status"],"MISSING_RETAINED_CONTRACT_HISTORY")
        rows[-1]["contract_oi"]["2026-12-29"]["lot"]=200
        self.assertEqual(post_expiry(days,rows)["status"],"LOT_SIZE_CHANGED")
    def test_weakening_and_premature_switch(self):
        days,rows=fixtures()
        rows[-1]["contract_oi"]["2026-12-29"].update(oi=950,delta=-70)
        self.assertEqual(post_expiry(days,rows)["status"],"RETAINED_OI_WEAKENED")
        rows[0]["expiry"]="2026-11-30"
        self.assertEqual(post_expiry(days,rows)["status"],"UNVERIFIED_EXPIRY_TRANSITION")
    def test_overlay_never_promotes_base_ineligible(self):
        days,rows=fixtures()
        sector={"sectors":{"A":{"status":"RESEARCH_ONLY","symbols":["S","T"],"rotation_watch":"PRICE_ROLLOVER_ROTATION_WATCH"}}}
        ranked={"A":[dict(symbol="S",rank=1,status="RESEARCH_ELIGIBLE"),dict(symbol="T",rank=2,status="WATCH_ONLY")]}
        p=dict(roll_percentile=85,cost_percentile=80,cost=1,state="NET_FLAT")
        q=dict(p,roll_percentile=75)
        r=overlay(ranked,sector,{"S":p,"T":p},{"S":q,"T":q},days,[{"S":x,"T":x} for x in rows],[])
        self.assertEqual(r["sectors"]["A"][0]["status"],"ROLLOVER_CONFLUENCE_WATCH")
        self.assertEqual(r["sectors"]["A"][1]["status"],"WATCH_ONLY")
        self.assertIn("BASE_NOT_ELIGIBLE",r["sectors"]["A"][1]["reasons"])
        self.assertFalse(r["production_certified"])
    def test_overlay_withholds_missing_sector_or_profile(self):
        days,rows=fixtures()
        ranked={"A":[dict(symbol="S",rank=1,status="RESEARCH_ELIGIBLE")]}
        x=overlay(ranked,{}, {}, {},days,[{"S":r} for r in rows],[])["sectors"]["A"][0]
        self.assertEqual(x["status"],"WATCH_ONLY")
        self.assertIn("MISSING_MATCHED_SECTOR_ROLLOVER",x["reasons"])
        self.assertIn("MISSING_STOCK_ROLLOVER",x["reasons"])
