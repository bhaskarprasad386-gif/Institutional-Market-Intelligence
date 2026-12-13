import unittest
from scripts.nse.positional_regime import market_context, research_candidates, VARIANTS


class PositionalRegimeTests(unittest.TestCase):
    def setUp(self):
        self.symbols=[f"S{i}" for i in range(40)]
        self.cash={s:dict(close=102) for s in self.symbols}
        self.history=[{s:dict(close=100 if i<15 else 101) for s in self.symbols} for i in range(20)]
        self.fo={s:dict(expiry="2026-12-29",oi_pct=1,near_delta=5,deferred_delta=2) for s in self.symbols}

    def test_market_regime_and_point_in_time_coverage(self):
        ctx=market_context(self.fo,self.cash,self.history)
        self.assertEqual(ctx["regime"],"BULLISH")
        self.assertEqual(ctx["coverage"],40)
        self.assertEqual(ctx["breadth"],1)

    def test_bearish_breadth(self):
        cash={s:dict(close=98) for s in self.symbols}
        self.assertEqual(market_context(self.fo,cash,self.history)["regime"],"BEARISH")

    def test_missing_breadth_no_classification(self):
        self.assertIsNone(market_context({"S0":self.fo["S0"]},self.cash,self.history))

    def test_filter_ablation_only_on_base_symbols(self):
        results=list(research_candidates(self.fo,self.cash,[self.fo,self.fo],self.history,{"S0"}))
        self.assertEqual({s for s,v in results},{"S0"})
        self.assertIn(("S0",VARIANTS[0]),results)
        self.assertIn(("S0",VARIANTS[2]),results)
        self.assertNotIn(("S0",VARIANTS[1]),results)

    def test_expiry_roll_does_not_count_as_persistence(self):
        prior={s:dict(x,expiry="2026-11-24") for s,x in self.fo.items()}
        results=list(research_candidates(self.fo,self.cash,[prior,self.fo],self.history,{"S0"}))
        self.assertNotIn(("S0",VARIANTS[2]),results)

    def test_migration_not_persistence(self):
        prior={s:dict(x,near_delta=-5) for s,x in self.fo.items()}
        results=list(research_candidates(self.fo,self.cash,[prior,self.fo],self.history,{"S0"}))
        self.assertNotIn(("S0",VARIANTS[2]),results)

    def test_discontinuity_excluded(self):
        cash=dict(self.cash,S0=dict(close=50))
        ctx=market_context(self.fo,cash,self.history)
        self.assertNotIn("S0",ctx["returns"])
        self.assertEqual(ctx["coverage"],39)
