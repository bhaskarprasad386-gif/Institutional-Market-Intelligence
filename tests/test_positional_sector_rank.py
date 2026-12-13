import unittest
from unittest.mock import patch
from scripts.nse.positional_sector_rank import rank_stocks,candidates,calibration,wilson

def features():
    return {s:dict(returns={5:2,20:6},above20=True,oi5=3,oi_positive_days=4,
        delivery_value_ratio=1.4,delivery_share_pp=5) for s in "ABCDE"}
def geometry():
    return dict(reference=100,invalidation=98.5,max_entry=101,resistance=106,
        risk_pct=1.5,reward_risk=3,source="CLOSE_PIVOT_PROXY")

class SectorRankingTests(unittest.TestCase):
    def setUp(self):
        self.sectors={"IT":dict(symbols=list("ABCDE"),phase="EMERGING",confirmation="SUPPORTED")}
        self.hist=[{s:{"close":100} for s in "ABCDE"} for _ in range(61)]
    @patch("scripts.nse.positional_sector_rank.structure",return_value=geometry())
    def test_rank_is_deterministic_one_stock_per_sector(self,mock):
        x=rank_stocks(self.sectors,features(),self.hist)
        self.assertEqual(x["IT"][0]["symbol"],"A")
        self.assertEqual(len(list(candidates(x))),1)
        self.assertEqual(x["IT"][0]["status"],"RESEARCH_ELIGIBLE")
    @patch("scripts.nse.positional_sector_rank.structure",return_value=geometry())
    def test_extended_and_unconfirmed_rejected(self,mock):
        f=features()
        f["A"]["returns"][20]=20
        f["B"].pop("oi5")
        x=rank_stocks(self.sectors,f,self.hist)
        by={r["symbol"]:r for r in x["IT"]}
        self.assertIn("EXTENDED_OR_WEAK_PRICE",by["A"]["reasons"])
        self.assertIn("MISSING_POSITIONING",by["B"]["reasons"])
        self.assertEqual(x["IT"][0]["symbol"],"C")
        self.sectors["IT"]["confirmation"]="UNCONFIRMED"
        self.assertEqual(list(candidates(rank_stocks(self.sectors,f,self.hist))),[])
    @patch("scripts.nse.positional_sector_rank.structure",return_value=dict(geometry(),max_entry=99))
    def test_chase_blocks_candidate(self,mock):
        x=rank_stocks(self.sectors,features(),self.hist)
        self.assertIn("GEOMETRY_CHASE",x["IT"][0]["reasons"])
        self.assertEqual(list(candidates(x)),[])
    def test_missing_history(self):
        self.assertEqual(rank_stocks(self.sectors,features(),self.hist[:-1]),{})
    def test_calibration_spaced_and_matured(self):
        rows=[dict(session=i,sector="IT",phase="EMERGING",relative15=1 if i<34 else -1) for i in (0,1,16,17,18,34)]
        r=calibration(rows,min_samples=2)
        self.assertEqual(r["observations"],3)
        self.assertEqual(r["evaluated_predictions"],1)
        self.assertAlmostEqual(r["brier_score"],.75**2)
        self.assertFalse(r["production_certified"])
    def test_insufficient_history_no_probability(self):
        r=calibration([dict(session=0,sector="IT",phase="EMERGING",relative15=1)])
        self.assertIsNone(r["summaries"][0]["historical_frequency"])
        self.assertIsNone(r["brier_score"])
        self.assertEqual(r["status"],"INSUFFICIENT_HISTORY")
        self.assertIsNone(wilson(0,0))
