import unittest
from scripts.nse.positional_breakout_quality import candle_acceptance,participation_persistence,rollover_cost_alignment,compare,GATES
def bars():
    return [dict(open=99,high=100.2,low=98.8,close=100,volume=1000,delivery=400) for _ in range(21)]+[
        dict(open=99,high=100.2,low=98.8,close=100,volume=1000,delivery=700) for _ in range(4)]+[
        dict(open=100,high=101.1,low=99.9,close=101,volume=1500,delivery=1100)]
def roll(r=80,c=80):
    return dict(expiry="2026-12-29",bucket="6_12",roll_percentile=r,cost_percentile=c,cost=.3)
def futures():
    return [{"contract_oi":{k:{"oi":100+i} for k in ("A","B")}} for i in range(6)]
class BreakoutQualityTests(unittest.TestCase):
    def test_wick_and_prior_high(self):
        x=bars();g={"pivot":100,"state":"TRIGGER"}
        self.assertEqual(candle_acceptance(x,g),"PASS")
        x[-1]["high"]=104
        self.assertEqual(candle_acceptance(x,g),"UPPER_WICK_REJECTION")
        x=bars();x[-2]["high"]=101.5
        self.assertEqual(candle_acceptance(x,g),"PRIOR_HIGH_NOT_CLEARED")
    def test_missing_ohlc_not_positive(self):
        x=bars();del x[-2]["high"]
        self.assertEqual(candle_acceptance(x,{"pivot":100,"state":"TRIGGER"}),"MISSING_OHLC")
    def test_participation_and_oi_fade(self):
        x=bars();f=futures();keys={"common_expiries":["A","B"]}
        self.assertEqual(participation_persistence(x,f,keys),"PASS")
        f[-1]["contract_oi"]["A"]["oi"]=90
        self.assertEqual(participation_persistence(x,f,keys),"OI_FADING")
        x=bars();x[-1]["delivery"]=500
        self.assertEqual(participation_persistence(x,futures(),keys),"DELIVERY_FADING")
        self.assertEqual(participation_persistence(bars(),futures(),{}),"MISSING_COMMON_OI")
    def test_rollover_divergence_and_regime(self):
        self.assertEqual(rollover_cost_alignment([roll(),roll(82,82),roll(85,85)]),"PASS")
        self.assertEqual(rollover_cost_alignment([roll(),roll(),roll(90,70)]),"ROLLOVER_COST_DIVERGENCE")
        self.assertEqual(rollover_cost_alignment([roll(),None,roll()]),"MISSING_ROLLOVER")
        self.assertEqual(rollover_cost_alignment([roll(),roll(),dict(roll(),bucket="0_5")]),"ROLLOVER_REGIME_CHANGED")
    def test_matched_comparison_keeps_missing_outcomes(self):
        good={k:"PASS" for k in GATES}
        rows=[dict(gates=good,outcome={"net15":1}),dict(gates=good,outcome=None),
              dict(gates=dict(good,CANDLE_ACCEPTANCE="MISSING_OHLC"),outcome={"net15":-1}),
              dict(gates=dict(good,CANDLE_ACCEPTANCE="UPPER_WICK_REJECTION"),outcome={"net15":-2})]
        r=compare(rows,lambda x:{"n":len(x)})
        self.assertEqual(r["ALL_GATES"]["groups"]["PASS"]["n"],1)
        self.assertEqual(r["ALL_GATES"]["missing_paths"]["PASS"],1)
        self.assertEqual(r["ALL_GATES"]["groups"]["MISSING"]["n"],1)
        self.assertEqual(r["ALL_GATES"]["groups"]["REJECTED"]["n"],1)
