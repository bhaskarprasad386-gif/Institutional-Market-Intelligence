import unittest
from scripts.nse.positional_sector_persistence import persistence,blocks,summarize
from scripts.nse.build_sector_catalysts import discovery_timestamp,publication_time,parse_rss

def history(returns):
    """Five sector members and 30 flat benchmark members, four 5-day blocks."""
    symbols=[f"S{i}" for i in range(5)]
    others=[f"B{i}" for i in range(30)]
    p=100
    rows=[{s:{"close":100} for s in symbols+others}]
    for r in returns:
        for _ in range(5):
            p*= (1+r/100)**.2
            rows.append({s:{"close":p if s in symbols else 100} for s in symbols+others})
    sectors={"IT":{"symbols":symbols,"confirmation":"SUPPORTED"}}
    return sectors,{s:{} for s in symbols+others},rows

class SectorPersistenceTests(unittest.TestCase):
    def test_persistent_strength(self):
        s,f,h=history([-1,2,3,4])
        x=persistence(s,f,h)["IT"]
        self.assertEqual(x["positive_block_streak"],3)
        self.assertEqual(x["state"],"PERSISTENT_STRENGTH")
        self.assertAlmostEqual(x["relative_blocks_pp"][-1],4)
    def test_early_rotation_and_loss(self):
        for returns,state in [([-2,-1,-2,3],"EARLY_ROTATION_WATCH"),([1,2,3,-1],"LEADERSHIP_LOSS_WATCH")]:
            s,f,h=history(returns)
            self.assertEqual(persistence(s,f,h)["IT"]["state"],state)
    def test_exhaustion_breadth_decline(self):
        s,f,h=history([1,2,5,2])
        # Two of five members lose relative strength in final block.
        for i in range(16,21):
            for symbol in ("S0","S1"):h[i][symbol]["close"]=h[15][symbol]["close"]*.998**(i-15)
        self.assertEqual(persistence(s,f,h)["IT"]["state"],"EXHAUSTION_WATCH")
    def test_no_partial_cohort_or_price_discontinuity(self):
        s,f,h=history([1,2,3,4])
        del h[2]["S0"]
        self.assertNotIn("IT",persistence(s,f,h))
        s,f,h=history([1,2,3,4])
        h[9]["S1"]["close"]=1
        self.assertIsNone(blocks(h,"S1"))
    def test_outcome_spacing(self):
        x=summarize([dict(session=i,date=str(i),sector="IT",relative10=1,relative15=1,persistence_state="EARLY_ROTATION_WATCH") for i in (0,1,16,17,34)])["EARLY_ROTATION_WATCH"]
        self.assertEqual(x["nonoverlapping_sector_observations"],3)
        self.assertIsNone(x["outperform15_pct"])
    def test_actual_nse_naive_time_is_labeled(self):
        t,basis=discovery_timestamp("12-Dec-2026 16:15:32","NSE_FINANCIALS")
        self.assertEqual(basis,"NSE_LOCAL_IST_ASSUMED")
        self.assertEqual(t.isoformat(),"2026-12-12T16:15:32+05:30")
        with self.assertRaises(ValueError):discovery_timestamp("12-Dec-2026 16:15:32","OTHER")
        with self.assertRaises(ValueError):publication_time("12-Dec-2026 16:15:32")
    def test_rss_preserves_availability_bound(self):
        raw=b'<rss><channel><item><title>ABC: Financial Results</title><link>https://nsearchives.nseindia.com/filing</link><pubDate>12-Dec-2026 16:15:32</pubDate></item></channel></rss>'
        d={}
        rows=parse_rss(raw,"NSE_FINANCIALS",{"example limited":"ABC"},"2026-12-13T12:00:00Z",d)
        self.assertEqual(rows[0]["publication_time_basis"],"NSE_LOCAL_IST_ASSUMED")
        self.assertEqual(rows[0]["observed_at"],"2026-12-13T12:00:00Z")
        self.assertEqual(rows[0]["kind"],"DISCOVERY_ONLY")
        self.assertEqual(d["assumed_ist_count"],1)
