import unittest
from scripts.nse.positional_options import snapshot,candidates,VARIANTS
from scripts.nse.positional_exits import exit_paths,exposure_diagnostic
from scripts.nse.import_positional_archives import parse_options

DAY="2026-12-11"
EXP="2026-12-29"

def chain():
    return [dict(symbol="A",tradeDate=DAY,expiryDate=EXP,instrumentType="STO",
        strike=k,optionType=side,openInterest=110 if side=="PE" else 100,
        changeOpenInterest=10 if side=="PE" else 0,volume=10,closePrice=2)
        for k in (96,100,104) for side in ("CE","PE")]

class OptionsResearchTests(unittest.TestCase):
    def test_same_contract_pcr(self):
        f={"A":dict(expiry=EXP,oi_pct=1,near_delta=1,deferred_delta=0)}
        cash={"A":dict(close=100)}
        r=snapshot(chain(),DAY,cash,f)["A"]
        self.assertAlmostEqual(r["oi_pcr"],1.1)
        self.assertAlmostEqual(r["prior_same_contract_pcr"],1)
        self.assertAlmostEqual(r["pcr_change"],.1)
        self.assertEqual(r["paired_strikes"],3)
        self.assertEqual(r["atm_straddle_pct"],4)
        self.assertEqual(list(candidates({"A":r},f,cash,{"A":dict(close=99)})),
            [("A",VARIANTS[0]),("A",VARIANTS[2])])

    def test_missing_pair_and_duplicate_fail(self):
        f={"A":dict(expiry=EXP)}
        cash={"A":dict(close=100)}
        self.assertEqual(snapshot(chain()[:-1],DAY,cash,f),{})
        self.assertEqual(snapshot(chain()+chain()[:1],DAY,cash,f),{})

    def test_legacy_option_parser(self):
        csv=b"INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,CLOSE,SETTLE_PR,OPEN_INT,CHG_IN_OI,CONTRACTS,TIMESTAMP\nOPTSTK,A,29-DEC-2026,100,PE,2,2,110,10,10,11-DEC-2026\n"
        r=parse_options(csv,DAY)[0]
        self.assertEqual(r["optionType"],"PE")
        self.assertEqual(r["changeOpenInterest"],10)

    def test_exit_decision_uses_next_close(self):
        r=exit_paths([100,97,95]+[100]*13,[100]*21)
        self.assertEqual(r["early_failure_3"]["day"],2)
        self.assertAlmostEqual(r["early_failure_3"]["net"],-5.3)

    def test_exposure_cap(self):
        rows=[dict(signal_date="01",last_date="17",symbol=str(i),r15=1) for i in range(8)]
        x=exposure_diagnostic(rows)
        self.assertEqual(x["accepted"],5)
        self.assertEqual(x["skipped"],3)
        self.assertEqual(x["max_used"],5)
