import unittest
from scripts.nse.positional_structure import structure, entry_geometry_at_price, structure_candidates


def history():
    # Repeating, non-flat prior pivots with ample overhead room.
    values=([98,99,100,101,100,99,98,99,100,99]*6)
    values[20]=112
    return [dict(close=p) for p in values]


class PositionalStructureTests(unittest.TestCase):
    def test_close_proxy_and_frozen_levels(self):
        g=structure(history(),dict(close=100.5))
        self.assertEqual(g["source"],"CLOSE_PIVOT_PROXY")
        self.assertLess(g["invalidation"],g["reference"])
        self.assertGreater(g["resistance"],g["reference"])

    def test_no_synthetic_resistance_in_price_discovery(self):
        g=structure(history(),dict(close=113))
        self.assertTrue(g["price_discovery"])
        self.assertIsNone(g["resistance"])
        self.assertIsNone(g["reward_risk"])

    def test_no_future_or_short_history(self):
        self.assertIsNone(structure(history()[1:],dict(close=100.5)))

    def test_discontinuity_blocks_research(self):
        self.assertIsNone(structure(history(),dict(close=50)))

    def test_real_ohlc_source(self):
        hist=[dict(close=r["close"],open=r["close"],high=r["close"]+.5,low=r["close"]-.5) for r in history()]
        g=structure(hist,dict(close=100.5,open=100,high=101,low=99.5))
        self.assertEqual(g["source"],"OHLC_PIVOTS")

    def test_price_gate_recalculates_reward_risk(self):
        g=dict(invalidation=98,max_entry=101,resistance=106)
        self.assertEqual(entry_geometry_at_price(g,100),"VALID")
        self.assertEqual(entry_geometry_at_price(g,98),"INVALIDATED")
        self.assertEqual(entry_geometry_at_price(g,102),"CHASE")
        self.assertEqual(entry_geometry_at_price(g,None),"MISSING")
        self.assertEqual(entry_geometry_at_price(dict(g,resistance=102),100),"INSUFFICIENT_ROOM")

    def test_migration_cannot_be_fresh_positioning(self):
        cash={"A":dict(close=100.5)}
        hist=[{"A":r} for r in history()]
        current={"A":dict(oi_pct=2,near_delta=-5,deferred_delta=10)}
        results=list(structure_candidates(current,cash,hist,set(),set()))
        self.assertEqual(results,[])
