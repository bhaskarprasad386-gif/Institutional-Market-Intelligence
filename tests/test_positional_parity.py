import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from replay_positional_parity import key,compare,ENGINES

class ParityTests(unittest.TestCase):
    def setUp(self):
        self.k=key(ENGINES[0],"X","2026-01-02","2026-01-02",30)
        self.e={"entryDate":"2026-01-05","entryPrice":100,"rsi":29.1,
                "targets":{str(n):{"status":"WIN","date":"2026-02-02"} for n in (10,20,30)}}
        self.a={**self.e,"targets":{str(n):{"status":"HIT","date":"2026-02-02"} for n in (10,20,30)}}
    def test_exact_row_never_authorizes_activation(self):
        x=compare({self.k:self.e},{self.k:self.a},{},{})
        self.assertEqual(x["rows"][0]["status"],"EXACT_MATCH")
        self.assertFalse(x["activationAuthorized"])
        self.assertEqual(x["status"],"PARITY_NOT_ESTABLISHED")
    def test_price_and_target_mismatch(self):
        a={**self.a,"entryPrice":102,"targets":{**self.a["targets"],"30":{"status":"HIT","date":"2026-02-03"}}}
        x=compare({self.k:self.e},{self.k:a},{},{})
        self.assertIn("ENTRY_PRICE",x["rows"][0]["differences"])
        self.assertIn("TARGET_30_DATE",x["rows"][0]["differences"])
    def test_missing_versus_unavailable(self):
        x=compare({self.k:self.e},{},{("X","2026-01-02"):{"status":"BLOCKED"}},{"BLOCKED":1})
        self.assertEqual(x["rows"][0]["status"],"UNCOMPARABLE")
        y=compare({self.k:self.e},{},{("X","2026-01-02"):{"status":"NO_SETUP"}},{})
        self.assertEqual(y["rows"][0]["status"],"MISSING_SIGNAL")
    def test_extra_signal(self):
        x=compare({}, {self.k:self.a},{},{})
        self.assertEqual(x["rows"][0]["status"],"EXTRA_SIGNAL")
    def test_all_engines_exact_but_research_only(self):
        keys=[key(e,"X","2026-01-02","2026-01-02",30) for e in ENGINES]
        x=compare(dict.fromkeys(keys,self.e),dict.fromkeys(keys,self.a),{}, {})
        self.assertEqual(x["status"],"RESEARCH_PARITY_MATCH")
        self.assertFalse(x["activationAuthorized"])
        y=compare(dict.fromkeys(keys,self.e),dict.fromkeys(keys,self.a),{}, {"BLOCKED":1})
        self.assertEqual(y["status"],"PARITY_NOT_ESTABLISHED")
