import tempfile
import unittest
import zipfile
from pathlib import Path
from nse_cm_zip_import import import_zip

NAME="BhavCopy_NSE_CM_0_0_0_20261215_F_0000.csv"
HEADER="TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric\n"
ROW="2026-12-15,ABC,EQ,100,110,90,105\n"

class ZipImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)/"cm.zip"
    def write(self,entries):
        with zipfile.ZipFile(self.p,"w") as z:
            for name,body in entries:
                z.writestr(name,body)
    def test_valid_unadjusted(self):
        self.write([(NAME,HEADER+ROW)])
        x=import_zip(self.p)
        self.assertEqual(len(x),1)
        self.assertIs(x[0]["adjusted"],False)
    def test_filename_date_mismatch(self):
        self.write([(NAME,HEADER+ROW.replace("2026-12-15","2026-12-14"))])
        with self.assertRaises(ValueError):
            import_zip(self.p)
    def test_traversal_member_rejected(self):
        self.write([("../"+NAME,HEADER+ROW)])
        with self.assertRaises(ValueError):
            import_zip(self.p)
    def test_multiple_members_rejected(self):
        self.write([(NAME,HEADER+ROW),("other.txt","hello")])
        with self.assertRaises(ValueError):
            import_zip(self.p)
    def test_size_limit(self):
        self.write([(NAME,HEADER+ROW)])
        with self.assertRaises(ValueError):
            import_zip(self.p,max_csv_bytes=20)
    def test_duplicate_symbol(self):
        self.write([(NAME,HEADER+ROW+ROW)])
        with self.assertRaises(ValueError):
            import_zip(self.p)
    def test_bad_schema(self):
        self.write([(NAME,"date,symbol\n2026-12-15,ABC\n")])
        with self.assertRaises(ValueError):
            import_zip(self.p)

if __name__=="__main__":
    unittest.main()
