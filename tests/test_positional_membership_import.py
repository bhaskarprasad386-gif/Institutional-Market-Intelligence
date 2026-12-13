import hashlib,tempfile,unittest
from pathlib import Path
from scripts.nse.positional_membership_import import convert,store
DAY="2025-06-02"
RAW=b"symbol,sector\nABC,TECH\nDEF,BANK\n"
def manifest(raw=RAW,**changes):
    r=dict(market_date=DAY,effective_date=DAY,verified=True,rights="PUBLIC_FACTS",
        complete_classification_scope=True,published_at="2025-06-02T09:00:00+05:30",
        historically_available_at="2025-06-02T10:00:00+05:30",reviewed_at="2025-06-03T10:00:00+05:30",
        availability_basis="REVIEWED_DATED_SOURCE",source_url="https://www.niftyindices.com/records",
        source_sha256=hashlib.sha256(raw).hexdigest())
    r.update(changes);return r
class MembershipImportTests(unittest.TestCase):
    def test_exact_date_and_source(self):
        r=convert(RAW,manifest(),{DAY})
        self.assertEqual(r["membership"],{"ABC":"TECH","DEF":"BANK"})
        self.assertEqual(r["marketDate"],DAY)
        self.assertEqual(r["asOf"],DAY)
    def test_no_current_mapping_backfill(self):
        for m in (manifest(effective_date="2025-06-03"),manifest(historically_available_at="2025-06-02T15:31:00+05:30"),
                  manifest(availability_basis="CURRENT_LIST"),manifest(verified=False)):
            with self.assertRaises(ValueError):convert(RAW,m,{DAY})
        with self.assertRaises(ValueError):convert(RAW,manifest(),set())
    def test_duplicate_and_digest(self):
        raw=b"symbol,sector\nABC,TECH\nABC,BANK\n"
        with self.assertRaises(ValueError):convert(raw,manifest(raw),{DAY})
        with self.assertRaises(ValueError):convert(RAW,manifest(source_sha256="bad"),{DAY})
    def test_preserve_existing_and_reject_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            r=convert(RAW,manifest(),{DAY})
            self.assertEqual(store(Path(d),r),"STORED")
            self.assertEqual(store(Path(d),r),"EXISTING_IDENTICAL")
            with self.assertRaises(ValueError):store(Path(d),dict(r,membership={"ABC":"BANK"}))
