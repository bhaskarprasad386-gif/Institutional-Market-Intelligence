import unittest
from datetime import date,timedelta
from scripts.nse.positional_sector_rollover import profiles,aggregate,summarize

class SectorRolloverTests(unittest.TestCase):
    def test_percentiles_prior_only_and_boundary_reset(self):
        days=[(date(2026,10,1)+timedelta(days=i)).isoformat() for i in range(40)]
        f=[{"S":dict(expiry="2027-01-28",full_roll=30+i/10,cost=1+i/100,
            contract_oi={"2027-01-28":dict(oi=1000+i*10,delta=10,lot=100),
                         "2027-02-25":dict(oi=500+i*5,delta=5,lot=100)},
            near_delta=10,deferred_delta=5,oi_pct=1)} for i in range(40)]
        r=profiles(days,f,[],{days[20],days[21],days[-1]})
        self.assertEqual(r[days[20]],{})
        self.assertEqual(r[days[21]]["S"]["roll_percentile"],100)
        self.assertEqual(r[days[21]]["S"]["prior_observations"],20)
        self.assertEqual(profiles(days[:22],f[:22],[],{days[21]})[days[21]],r[days[21]])
        reset=profiles(days,f,[{"symbol":"S","date":days[20]}],{days[-1]})
        self.assertEqual(reset[days[-1]],{})
    def test_matched_cohort_and_rotation(self):
        symbols=[f"S{i}" for i in range(10)]
        def row(p,state="NET_FLAT"):
            return dict(roll_percentile=p,cost_percentile=p,cost=1,state=state)
        curr={s:row(85 if i<4 else 45,"MIGRATION_NET_FLAT" if i<2 else "NET_EXPANSION_NO_NEAR_TO_DEFERRED_MIGRATION") for i,s in enumerate(symbols)}
        prev={s:row(40) for s in symbols}
        sectors={"A":{"symbols":symbols[:4],"phase":"EMERGING"},"B":{"symbols":symbols[4:],"phase":"NEUTRAL"}}
        r=aggregate(sectors,dict.fromkeys(symbols),curr,prev,min_market=5)
        a=r["sectors"]["A"]
        self.assertEqual(a["rotation_watch"],"PRICE_ROLLOVER_ROTATION_WATCH")
        self.assertEqual(a["relative_rank"],1)
        self.assertEqual(a["acceleration_pp"],40)
        self.assertEqual(a["migration_breadth"],.5)
        self.assertEqual(a["net_expansion_breadth"],.5)
        self.assertEqual(r["market_covered"],10)
    def test_missing_coverage_is_not_neutral_signal(self):
        sectors={"A":{"symbols":["a","b","c","d"],"phase":"LEADING"}}
        r=aggregate(sectors,{"a":{}},{},{"a":{}},min_market=1)
        self.assertEqual(r["status"],"INSUFFICIENT_MATCHED_MARKET")
        self.assertEqual(r["sectors"],{})
    def test_nonoverlap(self):
        rows=[dict(session=i,sector="A",watch="WATCH",relative10=1,relative15=2) for i in (10,12,27)]
        r=summarize(rows)
        self.assertEqual(r["observations"],2)
        self.assertFalse(r["production_certified"])
