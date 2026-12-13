import unittest
from scripts.nse.positional_accumulation import cash_features,futures_features,sector_context,candidates

def cash_row(p=100,volume=100,delivery=40):
    return dict(close=p,volume=volume,delivery=delivery)

def future_row(oi=1000,prev=990,basis=1,price=101,expiries=("2026-12-29","2027-01-25")):
    return dict(oi=oi,oi_pct=100*(oi/prev-1),near_delta=oi-prev,deferred_delta=0,
                futures_reference=price,basis=basis,expiry_set=expiries,
                contract_oi={expiries[0]:dict(oi=oi-200,delta=oi-prev,lot=100),expiries[1]:dict(oi=200,delta=0,lot=100)})

class PositionalAccumulationTests(unittest.TestCase):
    def test_delivery_baseline_does_not_include_recent_window(self):
        history=[cash_row() for _ in range(21)]+[cash_row(volume=150,delivery=90) for _ in range(4)]
        x=cash_features(history,cash_row(volume=150,delivery=90))
        self.assertAlmostEqual(x["delivery_value_ratio"],2.25)
        self.assertAlmostEqual(x["delivery_share_change_pp"],20)
        self.assertAlmostEqual(x["turnover_ratio"],1.5)

    def test_missing_delivery_not_synthesized(self):
        hist=[cash_row() for _ in range(25)]
        self.assertIsNone(cash_features(hist,cash_row(delivery=None)))
        self.assertIsNone(cash_features(hist,cash_row(volume=100,delivery=110)))
        self.assertIsNone(cash_features(hist,cash_row(p=50)))

    def test_expiry_set_and_oi_identity_continuity(self):
        rows=[future_row(1000+10*i,990+10*i) for i in range(6)]
        x=futures_features(rows[:-1],rows[-1])
        self.assertAlmostEqual(x["oi_change5_pct"],5)
        self.assertEqual(x["oi_positive_days"],5)
        self.assertIsNone(futures_features(rows[:-1],dict(rows[-1],expiry_set=("2027-01-25","2027-02-23"))))
        self.assertIsNone(futures_features(rows[:-1],dict(rows[-1],oi_pct=30)))

    def test_migration_not_fresh_accumulation(self):
        rows=[future_row(1000+10*i,990+10*i) for i in range(6)]
        self.assertIsNone(futures_features(rows[:-1],dict(rows[-1],near_delta=-5,deferred_delta=15)))

    def test_failed_breakout_and_breakdown(self):
        hist=[cash_row(100) for _ in range(24)]+[cash_row(103)]
        self.assertTrue(cash_features(hist,cash_row(99))["failed_breakout"])
        hist[-1]=cash_row(97)
        self.assertTrue(cash_features(hist,cash_row(100))["failed_breakdown"])

    def test_sector_excludes_subject_and_requires_coverage(self):
        features={str(i):{"ret5":float(i)} for i in range(30)}
        membership={str(i):"A" for i in range(6)}
        result=sector_context(features,membership)
        self.assertEqual(result["5"]["peer_count"],5)
        self.assertEqual(result["5"]["peer_ret5"],2)
        self.assertEqual(sector_context(features,{}),{})
        self.assertEqual(sector_context(features,{"0":"A"}),{})

    def test_no_future_history_or_index_candidates(self):
        result,coverage=candidates({},{"INDEX":cash_row()},[{}]*5,[{}]*25)
        self.assertEqual(result,[])
        self.assertEqual(coverage["cash_eligible"],0)

    def test_absorption_candidate_uses_only_prior_and_current(self):
        prices=[100,102,98,101,99]*4+[100]*5
        hist=[{"A":cash_row(p)} for p in prices]
        for d in hist[-4:]:
            d["A"]=cash_row(volume=150,delivery=90)
        fo=[{"A":future_row(1000+10*i,990+10*i)} for i in range(5)]
        current={"A":future_row(1050,1040)}
        found,coverage=candidates(current,{"A":cash_row(volume=150,delivery=90)},fo,hist)
        self.assertIn(("A","delivery_absorption"),found)
        self.assertEqual(coverage["futures_eligible"],1)

    def test_missing_lot_metadata_and_offsetting_contract_gaps(self):
        rows=[future_row(1000+10*i,990+10*i) for i in range(6)]
        bad=dict(rows[-1],contract_oi={})
        self.assertIsNone(futures_features(rows[:-1],bad))
        rows[-1]["contract_oi"]["2026-12-29"]["delta"]+=50
        rows[-1]["contract_oi"]["2027-01-25"]["delta"]-=50
        self.assertIsNone(futures_features(rows[:-1],rows[-1]))
