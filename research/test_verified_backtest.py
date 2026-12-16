import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from verified_backtest import run_verified

class VerifiedBacktestTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.archive=self.root/"archive";self.archive.mkdir()
        self.stock=self.root/"stock.csv";self.bench=self.root/"bench.csv"
        with self.stock.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["date","symbol","open","high","low","close","adjusted"])
            w.writerow(["2026-01-01","ABC",100,105,95,101,"true"])
        with self.bench.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["date","close"]);w.writerow(["2026-01-01",20000])
        (self.archive/"2026-01-01.json").write_text(json.dumps({
            "marketDate":"2026-01-01","rows":[{"symbol":"ABC","series":"EQ","closePrice":100}]}))
        self.manifest=self.root/"manifest.json"
        self.doc={"schema_version":1,"symbol":"ABC",
                  "stock":{"source_url":"https://example.org/stock","retrieved_at":"2026-12-16",
                           "sha256":hashlib.sha256(self.stock.read_bytes()).hexdigest()},
                  "benchmark":{"source_url":"https://example.org/index","retrieved_at":"2026-12-16",
                               "sha256":hashlib.sha256(self.bench.read_bytes()).hexdigest()},
                  "corporate_actions":{"verified":True,"verification_reference":"review-1"}}
    def run_case(self):
        self.manifest.write_text(json.dumps(self.doc))
        return run_verified(self.archive,self.stock,self.bench,self.manifest,
                            symbol="ABC",min_sessions=1)
    def test_verified_input_without_trades(self):
        x=self.run_case()
        self.assertTrue(x["eligible"])
        self.assertIsNone(x["win_rate_pct"])
    def test_unreviewed_corporate_actions_block(self):
        self.doc["corporate_actions"]["verified"]=False
        x=self.run_case()
        self.assertEqual(x["stage"],"PROVENANCE")
        self.assertFalse(x["eligible"])
    def test_tampered_stock_blocks(self):
        self.stock.write_text("tampered")
        x=self.run_case()
        self.assertIn("STOCK_HASH_MISMATCH",x["errors"])
    def test_missing_benchmark_session_blocks(self):
        self.bench.write_text("date,close\\n2026-01-02,20000\\n")
        self.doc["benchmark"]["sha256"]=hashlib.sha256(self.bench.read_bytes()).hexdigest()
        x=self.run_case()
        self.assertEqual(x["stage"],"DATA_QUALITY")
        self.assertFalse(x["eligible"])

if __name__=="__main__":
    unittest.main()
