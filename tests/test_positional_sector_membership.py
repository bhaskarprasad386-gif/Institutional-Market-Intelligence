import json,tempfile,unittest
from pathlib import Path
from scripts.nse.build_fo_sector_membership import parse,build,persist,observed_memberships
NOW="2026-12-13T12:00:00+00:00"
def csv_data():
    return ("Company Name,Industry,Symbol,Series\n"+"".join(f"Company {i},Sector {i%10},S{i},EQ\n" for i in range(500))).encode()
class SectorMembershipTests(unittest.TestCase):
    def test_complete_and_duplicate(self):
        self.assertEqual(len(parse(csv_data())),500)
        with self.assertRaises(ValueError):parse(b"Company Name,Industry,Symbol,Series\nA,IT,A,EQ\n")
        with self.assertRaises(ValueError):parse(csv_data()+b"Duplicate,IT,S0,EQ\n")
    def test_stock_only_and_unmapped_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"nse-fo-latest.json").write_text(json.dumps({"marketDate":"2026-12-11","rows":[{"symbol":s,"instrumentType":k,"tradeDate":"2026-12-11"} for s,k in [("S0","STF"),("S0","STF"),("S1","FUTSTK"),("UNKNOWN","STF"),("NIFTY","IDF")]]}))
            x=build(root,NOW,lambda _:csv_data())
            self.assertEqual(x["universe_count"],3)
            self.assertEqual(x["mapped_count"],2)
            self.assertEqual(x["unmapped"],["UNKNOWN"])
            persist(root,x)
            self.assertTrue((root/"fo-sector-observations"/"2026-12-13.json").exists())
            self.assertFalse((root/"fo-sector-observations"/"2026-12-11.json").exists())
            y=build(root,NOW,lambda _:b"invalid")
            self.assertEqual(y["status"],"UNAVAILABLE")
            persist(root,y)
            self.assertEqual(json.loads((root/"fo-sector-observations"/"2026-12-13.json").read_text())["mapped_count"],2)

    def test_observed_membership_only_after_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=dict(status="FETCHED",observed_at="2026-12-14T13:30:00+00:00",market_date="2026-12-14",
                mapped_count=50,stocks=[dict(symbol=f"S{i}",sector="IT") for i in range(50)])
            persist(root,data)
            result=observed_memberships(root,["2026-12-11","2026-12-14","2026-12-15","2026-12-22"])
            self.assertEqual(set(result),{"2026-12-15"})
            self.assertEqual(len(result["2026-12-15"]),50)
