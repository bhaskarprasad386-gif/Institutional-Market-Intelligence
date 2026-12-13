import unittest
from unittest.mock import patch
from datetime import date,timedelta
from scripts.nse.positional_early_accumulation import setup,run,ARMS

def rows(price):
    closes=[90+i*.5 for i in range(20)]+[99.5,100,99.7,99.4,99.6,price]
    return [dict(close=p,volume=1000,delivery=400 if i<21 else 700) for i,p in enumerate(closes)]

class EarlyAccumulationTests(unittest.TestCase):
    def test_pre_and_trigger_use_same_frozen_pivot(self):
        a=setup(rows(99.8));b=setup(rows(100.5))
        self.assertEqual(a["state"],"PRE")
        self.assertEqual(b["state"],"TRIGGER")
        self.assertEqual(a["pivot"],b["pivot"])
        self.assertEqual(a["compression_pct"],b["compression_pct"])
    def test_no_chase_or_missing_delivery(self):
        self.assertIsNone(setup(rows(102)))
        x=rows(100.5);x[-1]["delivery"]=None
        self.assertIsNone(setup(x))
    @patch("scripts.nse.positional_early_accumulation.profiles")
    @patch("scripts.nse.positional_early_accumulation.common_contract_features")
    @patch("scripts.nse.positional_early_accumulation.setup")
    def test_independent_arms_and_boundary(self,g,f,p):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(150)]
        g.return_value={"state":"PRE"}
        f.return_value=({"oi_change5_pct":3,"oi_positive_days":4},"OK")
        p.return_value={day:{"S":dict(roll_percentile=80,cost_percentile=80,cost=1)} for day in days}
        cash=[{"S":{"close":100}} for _ in days]
        futures=[{"S":{}} for _ in days]
        r=run(days,cash,futures,{},[])
        v=r["splits"]["development"]["variants"]
        self.assertGreater(v[ARMS[0]]["n"],0)
        self.assertEqual(v[ARMS[0]],v[ARMS[2]])
        self.assertEqual(v[ARMS[1]]["n"],0)
        self.assertAlmostEqual(v[ARMS[0]]["net15"],-.3)
        changed=run(days,cash,futures,{},[{"symbol":"S","date":days[30]}])
        self.assertGreater(changed["splits"]["development"]["counts"]["action_boundary"],0)
        self.assertFalse(r["production_certified"])
    @patch("scripts.nse.positional_early_accumulation.setup",return_value={"state":"TRIGGER"})
    @patch("scripts.nse.positional_early_accumulation.common_contract_features",return_value=(None,"MISSING"))
    def test_missing_oi_is_not_confirmation(self,f,g):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(150)]
        r=run(days,[{"S":{"close":100}} for _ in days],[{"S":{}} for _ in days],{},[])
        for split in r["splits"].values():
            self.assertEqual(split["counts"]["cash_setup"],split["counts"]["oi_unconfirmed"])
            self.assertTrue(all(x["n"]==0 for x in split["variants"].values()))
