import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from provenance_manifest import verify_manifest

class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.stock=self.root/"stock.csv";self.stock.write_text("a,b\\n1,2\\n")
        self.bench=self.root/"bench.csv";self.bench.write_text("a,b\\n3,4\\n")
        self.doc={"schema_version":1,"symbol":"ABC",
                  "stock":{"source_url":"https://example.org/stock","retrieved_at":"2026-12-16",
                           "sha256":hashlib.sha256(self.stock.read_bytes()).hexdigest()},
                  "benchmark":{"source_url":"https://example.org/bench","retrieved_at":"2026-12-16",
                               "sha256":hashlib.sha256(self.bench.read_bytes()).hexdigest()},
                  "corporate_actions":{"verified":True,"verification_reference":"audit-001"}}
    def check(self):
        p=self.root/"manifest.json";p.write_text(json.dumps(self.doc))
        return verify_manifest(p,self.stock,self.bench,symbol="ABC")
    def test_valid_manifest(self):
        self.assertTrue(self.check()["eligible"])
    def test_modified_stock_fails(self):
        self.stock.write_text("changed")
        self.assertIn("STOCK_HASH_MISMATCH",self.check()["errors"])
    def test_unverified_actions_fail(self):
        self.doc["corporate_actions"]["verified"]=False
        self.assertIn("CORPORATE_ACTION_VERIFICATION_MISSING",self.check()["errors"])
    def test_symbol_mismatch(self):
        self.doc["symbol"]="XYZ"
        self.assertIn("SYMBOL_MISMATCH",self.check()["errors"])
    def test_missing_source(self):
        self.doc["benchmark"]["source_url"]=""
        self.assertIn("BENCHMARK_SOURCE_MISSING",self.check()["errors"])

if __name__=="__main__":
    unittest.main()
