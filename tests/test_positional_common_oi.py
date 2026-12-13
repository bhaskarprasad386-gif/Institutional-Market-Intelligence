import unittest
from scripts.nse.positional_common_oi import common_contract_features,audit

def window():
    rows=[]
    for i in range(6):
        # Two fixed common expiries hold over 80% of reported OI.
        c={"B":{"oi":500+i*10,"delta":10,"lot":100},
           "C":{"oi":400+i*5,"delta":5,"lot":100},
           ("A" if i<3 else "D"):{"oi":50,"delta":0,"lot":100}}
        rows.append(dict(contract_oi=c,expiry_set=tuple(sorted(c)),oi=sum(x["oi"] for x in c.values()),
            oi_pct=1,near_delta=0,deferred_delta=15,futures_reference=100,basis=0))
    return rows

class CommonOITests(unittest.TestCase):
    def test_common_expiry_cohort_excludes_new_contracts(self):
        x,status=common_contract_features(window())
        self.assertEqual(status,"COMPARABLE_COMMON_COHORT")
        self.assertEqual(x["common_expiries"],["B","C"])
        self.assertAlmostEqual(x["oi_change5_pct"],100*75/900)
        self.assertEqual(x["oi_positive_days"],5)
        self.assertTrue(x["expiry_set_changed"])
        self.assertFalse(x["units_verified"])
    def test_low_coverage_and_missing_expiry(self):
        rows=window()
        rows[0]["contract_oi"]["A"]["oi"]=500
        self.assertEqual(common_contract_features(rows)[1],"INSUFFICIENT_COMMON_OI_COVERAGE")
        rows=window()
        del rows[0]["contract_oi"]["B"]
        self.assertEqual(common_contract_features(rows)[1],"INSUFFICIENT_COMMON_EXPIRIES")
    def test_lot_and_delta_integrity(self):
        rows=window()
        rows[3]["contract_oi"]["B"]["lot"]=200
        self.assertEqual(common_contract_features(rows)[1],"LOT_SIZE_CHANGED")
        rows=window()
        rows[3]["contract_oi"]["B"]["delta"]=99
        self.assertEqual(common_contract_features(rows)[1],"REPORTED_OI_MISMATCH")
    def test_migration_not_accepted(self):
        rows=window()
        rows[3]["near_delta"]=-10
        self.assertEqual(common_contract_features(rows)[1],"NEAR_DEFERRED_MIGRATION")
    def test_audit_boundary_and_strict_rejection(self):
        days=["2026-12-0"+str(i) for i in range(1,7)]
        rows=[{"S":r} for r in window()]
        x=audit(days,rows,[])
        self.assertEqual(x["counts"]["common_only"],1)
        self.assertEqual(x["strict_first_rejections"]["EXPIRY_SET_CHANGED"],1)
        self.assertEqual(x["counts"]["common_only_participation"],1)
        y=audit(days,rows,[{"symbol":"S","date":days[3]}])
        self.assertEqual(y["counts"]["boundary_excluded"],1)
        self.assertEqual(y["counts"].get("common_only",0),0)
