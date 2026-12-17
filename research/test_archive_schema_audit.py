import json
import tempfile
import unittest
from pathlib import Path
from archive_schema_audit import audit_archive

class ArchiveSchemaAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
    def write(self, rows, name="2026-01-01.json"):
        (self.folder/name).write_text(json.dumps({"marketDate":name[:-5],"rows":rows}),encoding="utf-8")
    def test_real_cash_archive_close_only_rejected(self):
        self.write([{"symbol":"ABC","series":"EQ","closePrice":100,"deliveryPct":45}])
        x=audit_archive(self.folder)
        self.assertFalse(x["eligible_for_ohlc_backtest"])
        self.assertIn("MISSING_OHLC",x["errors"])
        self.assertIn("MISSING_BENCHMARK",x["errors"])
    def test_complete_schema_eligible(self):
        self.write([{"symbol":"ABC","series":"EQ","open":100,"high":110,
                     "low":90,"close":105,"benchmark_close":22000}])
        self.assertTrue(audit_archive(self.folder)["eligible_for_ohlc_backtest"])
    def test_duplicate_symbols_rejected(self):
        self.write([{"symbol":"ABC","series":"EQ"},{"symbol":"ABC","series":"EQ"}])
        self.assertIn("INVALID_ARCHIVE_FILES",audit_archive(self.folder)["errors"])
    def test_empty_archive(self):
        self.assertIn("NO_ARCHIVE_FILES",audit_archive(self.folder)["errors"])
    def test_wrong_date(self):
        self.write([{"symbol":"ABC","series":"EQ"}],name="2026-01-02.json")
        doc=self.folder/"2026-01-02.json"
        obj=json.loads(doc.read_text());obj["marketDate"]="2026-01-01"
        doc.write_text(json.dumps(obj))
        self.assertFalse(audit_archive(self.folder)["eligible_for_ohlc_backtest"])

if __name__=="__main__":
    unittest.main()
