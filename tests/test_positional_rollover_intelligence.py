import unittest
from datetime import date,timedelta
from scripts.nse.positional_rollover_intelligence import bucket,percentile,transition,run

def snapshot(i,expiry="2027-01-28"):
    return dict(expiry=expiry,expiry_set=(expiry,"2027-02-25"),full_roll=30+i/10,cost=1+i/100,
                contract_oi={expiry:dict(oi=1000+i*10,delta=10,lot=100),
                             "2027-02-25":dict(oi=500+i*5,delta=5,lot=100)},
                near_delta=10,deferred_delta=5,oi_pct=1,oi=1500+i*15,futures_reference=100,basis=0)

class RolloverIntelligenceTests(unittest.TestCase):
    def test_cycle_buckets_and_history_minimum(self):
        self.assertEqual(bucket("2026-12-11","2026-12-15"),"0_5")
        self.assertEqual(bucket("2026-12-11","2026-12-20"),"6_12")
        self.assertEqual(bucket("2026-12-11","2026-12-29"),"13_20")
        self.assertIsNone(bucket("2026-12-11","2026-12-10"))
        self.assertIsNone(percentile(100,[1]*19))
        self.assertEqual(percentile(1,[1]*20),50)
        self.assertEqual(percentile(100,list(range(20))),100)
    def test_migration_and_expansion_are_separate(self):
        a=snapshot(0);b=snapshot(1)
        self.assertEqual(transition(a,b),"NET_EXPANSION_NO_NEAR_TO_DEFERRED_MIGRATION")
        b["contract_oi"][b["expiry"]].update(oi=990,delta=-10)
        b["contract_oi"]["2027-02-25"].update(oi=510,delta=10)
        b.update(near_delta=-10,deferred_delta=10,oi_pct=0)
        self.assertEqual(transition(a,b),"MIGRATION_NET_FLAT")
        b["oi_pct"]=1
        self.assertEqual(transition(a,b),"MIGRATION_WITH_NET_EXPANSION")
        b["contract_oi"][b["expiry"]]["lot"]=200
        self.assertEqual(transition(a,b),"LOT_SIZE_CHANGED")
    def test_prior_only_percentiles_and_independent_arms(self):
        days=[(date(2026,10,1)+timedelta(days=i)).isoformat() for i in range(100)]
        f=[{"S":snapshot(i)} for i in range(len(days))]
        cash=[{"S":dict(close=100,volume=100,delivery=40)} for _ in days]
        result=run(days,cash,f,{},[])
        d=result["splits"]["development"]
        self.assertGreater(d["counts"]["insufficient_cycle_history"],0)
        self.assertGreater(d["variants"]["CYCLE_HIGH_ROLLOVER_COST"]["n"],0)
        self.assertGreater(d["variants"]["CYCLE_ROLLOVER_FRESH_OI"]["n"],0)
        self.assertEqual(d["variants"]["CYCLE_ROLLOVER_MIGRATION"]["n"],0)
        self.assertEqual(d["variants"]["CYCLE_ROLLOVER_CASH_OI"]["n"],0)
        self.assertFalse(result["production_certified"])
    def test_action_resets_past_percentile(self):
        days=[(date(2026,10,1)+timedelta(days=i)).isoformat() for i in range(100)]
        f=[{"S":snapshot(i)} for i in range(len(days))]
        cash=[{"S":dict(close=100)} for _ in days]
        a=run(days,cash,f,{},[])
        b=run(days,cash,f,{},[{"symbol":"S","date":days[20]}])
        self.assertEqual(b["splits"]["development"]["counts"]["boundary_reset"],1)
        self.assertLess(b["splits"]["development"]["counts"]["cycle_percentile_available"],a["splits"]["development"]["counts"]["cycle_percentile_available"])
