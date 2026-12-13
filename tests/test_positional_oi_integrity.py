import unittest
from scripts.nse.positional_oi_integrity import continuity,audit
from scripts.nse.positional_corporate_actions import cash_participation_window,load_actions

def snap(a=800,b=200,da=10,db=0,lot=100):
    return {"contract_oi":{"2026-12-29":{"oi":a,"delta":da,"lot":lot},
                            "2027-01-25":{"oi":b,"delta":db,"lot":lot}}}

class OIIntegrityTests(unittest.TestCase):
    def test_contract_identity_not_aggregate_identity(self):
        self.assertEqual(continuity(snap(),snap(a=810)),"SAME_EXPIRY_REPORTED_OI_CONTINUOUS")
        self.assertEqual(continuity(snap(),snap(a=810,da=50,db=-40)),"REPORTED_OI_MISMATCH")
    def test_missing_and_changed_lot(self):
        self.assertEqual(continuity(snap(),snap(a=810,lot=None)),"MISSING_LOT_SIZE")
        self.assertEqual(continuity(snap(),snap(a=810,lot=200)),"LOT_SIZE_CHANGED")
        self.assertEqual(continuity({},snap()),"MISSING_CONTRACT_METADATA")
    def test_expiry_and_corporate_action_boundaries(self):
        a=snap();b=snap(a=810)
        self.assertEqual(continuity(a,b,True),"CORPORATE_ACTION_BOUNDARY")
        b["contract_oi"].pop("2027-01-25")
        self.assertEqual(continuity(a,b),"EXPIRY_SET_CHANGED")
    def test_archive_boundary_prevents_positive_classification(self):
        x=audit(["2026-12-10","2026-12-11"],[{"A":snap()},{"A":snap(a=810)}],{},
                [{"symbol":"A","date":"2026-12-11"}])
        self.assertEqual(x["counts"],{"CORPORATE_ACTION_BOUNDARY":1})
        self.assertFalse(x["units_verified"])
    def test_cash_participation_value_invariance(self):
        rows=[dict(close=100,volume=20,delivery=10),dict(close=51,volume=42,delivery=21)]
        result,applied=cash_participation_window("BPCL",["2024-06-20","2024-06-21"],rows,load_actions())
        self.assertEqual(applied,["2024-06-21"])
        self.assertEqual(result[0],dict(close=50,volume=40,delivery=20))
        self.assertEqual(result[0]["close"]*result[0]["delivery"],rows[0]["close"]*rows[0]["delivery"])
        self.assertEqual(result[-1],rows[-1])
        self.assertEqual(rows[0]["volume"],20)
    def test_missing_quantity_remains_missing_and_no_future_adjustment(self):
        a=load_actions()
        rows=[dict(close=100,volume=None,delivery=None),dict(close=51,volume=42,delivery=21)]
        x,_=cash_participation_window("BPCL",["2024-06-20","2024-06-21"],rows,a)
        self.assertIsNone(x[0]["volume"])
        self.assertEqual(cash_participation_window("BPCL",["2024-06-20"],rows[:1],a),(rows[:1],[]))
