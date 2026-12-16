import csv,hashlib,json,tempfile,unittest
from pathlib import Path
from annual_nse_adjustment import build_adjusted
class AdjustmentTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        d=Path(t.name);self.v=d/"verified.csv";self.a=d/"actions.csv";self.m=d/"manifest.json"
    def setup_data(self,approved="yes",factor="0.5"):
        with self.v.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["symbol","date","open","high","low","close","source_id","raw_unadjusted"])
            for day in ("2022-01-03","2022-01-05"):
                w.writerow(["ABC",day,100,110,90,105,"independent-reference","true"])
        with self.a.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["symbol","ex_date","price_factor","event_id","approved"])
            w.writerow(["ABC","2022-01-04",factor,"split-1",approved])
        manifest={"schema_version":1,"symbol":"ABC",
                  "corporate_action_method":"pre_ex_date_price_multiplier"}
        for label,path in (("verified",self.v),("actions",self.a)):
            manifest[label]={"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                             "source_id":"independent-source","reviewed":True}
        self.m.write_text(json.dumps(manifest))
    def test_pre_ex_date_only(self):
        self.setup_data()
        x=build_adjusted(self.v,self.a,self.m,symbol="ABC")
        self.assertEqual(x["bars"][0]["close"],"52.5")
        self.assertEqual(x["bars"][1]["close"],"105")
    def test_reject_unapproved_action(self):
        self.setup_data(approved="no")
        with self.assertRaises(ValueError):build_adjusted(self.v,self.a,self.m,symbol="ABC")
    def test_reject_zero_factor(self):
        self.setup_data(factor="0")
        with self.assertRaises(ValueError):build_adjusted(self.v,self.a,self.m,symbol="ABC")
    def test_reject_tampered_source(self):
        self.setup_data();self.a.write_text(self.a.read_text()+"\n")
        with self.assertRaises(ValueError):build_adjusted(self.v,self.a,self.m,symbol="ABC")
    def test_reject_wrong_symbol(self):
        self.setup_data()
        with self.assertRaises(ValueError):build_adjusted(self.v,self.a,self.m,symbol="XYZ")
    def test_reject_double_adjustment(self):
        self.setup_data();self.v.write_text(self.v.read_text().replace(",true\n",",false\n"))
        m=json.loads(self.m.read_text());m["verified"]["sha256"]=hashlib.sha256(self.v.read_bytes()).hexdigest()
        self.m.write_text(json.dumps(m))
        with self.assertRaises(ValueError):build_adjusted(self.v,self.a,self.m,symbol="ABC")
if __name__=="__main__":unittest.main()
