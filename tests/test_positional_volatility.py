import unittest
from scripts.nse.positional_volatility import price,implied,surface,wall_change,realized_context
from scripts.nse.positional_options import snapshot

DAY="2026-12-11"
NEAR="2026-12-29"
NEXT="2027-01-25"

def chain(expiry,dte,iv,kind="STO"):
    return [dict(symbol="A",tradeDate=DAY,expiryDate=expiry,instrumentType=kind,
        strike=k,optionType=side,openInterest=100,changeOpenInterest=0,volume=10,
        closePrice=price(100,k,dte/365,.06,iv,side))
        for k in (96,100,104) for side in ("CE","PE")]

class StockVolatilityTests(unittest.TestCase):
    def test_black76_inversion(self):
        for side in ("CE","PE"):
            premium=price(100,102,.1,.06,.3,side)
            x=implied(100,102,.1,.06,premium,side)
            self.assertAlmostEqual(x["iv"],.3,places=9)
            self.assertGreater(x["gamma_futures"],0)
            self.assertGreater(x["vega_per_vol_point"],0)

    def test_reject_invalid_premium(self):
        self.assertIsNone(implied(100,80,.1,.06,1,"CE"))
        self.assertIsNone(implied(100,100,.1,.06,110,"CE"))

    def test_same_expiry_and_term_structure(self):
        f={"A":dict(expiry=NEAR,futures_reference=100,next_expiry=NEXT,next_futures_reference=100)}
        x=snapshot(chain(NEAR,18,.25)+chain(NEXT,45,.32),DAY,{"A":dict(close=100)},f)["A"]
        self.assertAlmostEqual(x["volatility_model"]["atm_iv_pct"],25)
        self.assertAlmostEqual(x["iv_term_slope_vol_points"],7)
        self.assertAlmostEqual(x["volatility_model"]["wing_skew_vol_points"],0)
        self.assertGreater(x["volatility_model"]["unsigned_gamma_peak_share"],0)

    def test_index_options_not_admitted(self):
        f={"A":dict(expiry=NEAR,futures_reference=100)}
        self.assertEqual(snapshot(chain(NEAR,18,.25,"IDO"),DAY,{"A":dict(close=100)},f),{})

    def test_no_futures_reference_no_model(self):
        x=snapshot(chain(NEAR,18,.25),DAY,{"A":dict(close=100)},{"A":dict(expiry=NEAR)})["A"]
        self.assertNotIn("volatility_model",x)

    def test_parity_mismatch_no_model(self):
        rows=chain(NEAR,18,.25)
        for r in rows:
            if r["optionType"]=="CE":
                r["closePrice"]+=20
        x=snapshot(rows,DAY,{"A":dict(close=100)},{"A":dict(expiry=NEAR,futures_reference=100)})["A"]
        self.assertNotIn("volatility_model",x)

    def test_wall_migration_uses_same_strikes(self):
        band={96:{"CE":dict(openInterest=50,changeOpenInterest=-100),"PE":dict(openInterest=90,changeOpenInterest=0)},
              104:{"CE":dict(openInterest=120,changeOpenInterest=50),"PE":dict(openInterest=80,changeOpenInterest=0)}}
        x=wall_change(band,100)
        self.assertEqual(x["call_wall_shift_pct"],8)
        self.assertAlmostEqual(x["call_prior_wall_oi_change_pct"],-100*100/150)

    def test_realized_context_no_future_and_discontinuity(self):
        x={"A":{"volatility_model":{"atm_iv_pct":25}}}
        hist=[{"A":{"close":100+i*.1}} for i in range(20)]
        realized_context(x,{"A":{"close":102}},hist)
        self.assertGreater(x["A"]["realized_vol_20_pct"],0)
        y={"A":{"volatility_model":{"atm_iv_pct":25}}}
        realized_context(y,{"A":{"close":50}},hist)
        self.assertNotIn("realized_vol_20_pct",y)
