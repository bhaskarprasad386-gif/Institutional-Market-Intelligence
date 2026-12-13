import json,tempfile,unittest
from pathlib import Path
from scripts.nse.positional_recovery_batch import run,KEYS

def inventory(n):
    return dict(**{k:n for k in KEYS},missing_sessions=[{}] if n else [])
def execute(base,workspace,values,source_status="BOUNDED_BATCH_COMPLETE",rejections=0,**kw):
    it=iter(values);calls=[]
    def recover(*args):
        calls.append(args)
        return dict(status=source_status,requests=2,results=[])
    result=run(base,workspace,True,seed_fn=lambda *_:None,
        inventory_fn=lambda _:next(it),recover_fn=recover,
        ingest_fn=lambda *a,**k:{"cash":{"rejected":[{}]*rejections}},pause=lambda _:None,**kw)
    return result,calls
class RecoveryBatchTests(unittest.TestCase):
    def test_progress_and_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/"base";w=Path(d)/"work"
            result,calls=execute(b,w,[inventory(3),inventory(2),inventory(0)],max_batches=2)
            self.assertEqual(result["status"],"INVENTORY_COMPLETE")
            self.assertEqual(result["requests"],4)
            self.assertEqual(len(calls),2)
            self.assertEqual(json.loads((w/"recovery-checkpoint.json").read_text()),result)
    def test_blocked_source_never_retries(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/"base";w=Path(d)/"work"
            r,c=execute(b,w,[inventory(3),inventory(2)],source_status="SOURCE_ACCESS_BLOCKED",max_batches=5)
            self.assertEqual(r["status"],"SOURCE_ACCESS_BLOCKED")
            self.assertEqual(len(c),1)
    def test_no_progress_or_regression(self):
        for n,status in [(3,"NO_COVERAGE_PROGRESS"),(4,"COVERAGE_REGRESSION")]:
            with tempfile.TemporaryDirectory() as d:
                r,c=execute(Path(d)/"base",Path(d)/"work",[inventory(3),inventory(n)],max_batches=5)
                self.assertEqual(r["status"],status)
                self.assertEqual(len(c),1)
    def test_rejection_stops_even_with_progress(self):
        with tempfile.TemporaryDirectory() as d:
            r,c=execute(Path(d)/"base",Path(d)/"work",[inventory(3),inventory(2)],rejections=1,max_batches=5)
            self.assertEqual(r["status"],"IMPORT_REVIEW_REQUIRED")
            self.assertEqual(len(c),1)
    def test_authorization_and_limit_before_creation(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/"base";w=Path(d)/"work"
            with self.assertRaises(ValueError):run(b,w)
            with self.assertRaises(ValueError):run(b,w,True,max_batches=6)
            self.assertFalse(w.exists())

    def test_block_persists_and_offline_import_does_not_retry(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/"base";w=Path(d)/"work"
            result,calls=execute(b,w,[inventory(3),inventory(3)],source_status="SOURCE_ACCESS_BLOCKED")
            self.assertEqual(result["status"],"SOURCE_ACCESS_BLOCKED")
            self.assertTrue((w/"source-access-block.json").exists())
            result,calls=execute(b,w,[])
            self.assertEqual(result["status"],"SOURCE_ACCESS_REVIEW_REQUIRED")
            self.assertEqual(calls,[])
            result,calls=execute(b,w,[inventory(3),inventory(2)],offline_only=True)
            self.assertEqual(result["status"],"OFFLINE_IMPORT_COMPLETE")
            self.assertTrue(result["source_access_blocked"])
            self.assertEqual(calls,[])
            self.assertTrue((w/"source-access-block.json").exists())
    def test_supplement_conflicts_stop_batch(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/"base";w=Path(d)/"work"
            it=iter([inventory(3),inventory(2)])
            result=run(b,w,True,max_batches=5,seed_fn=lambda *_:None,
                inventory_fn=lambda _:next(it),
                recover_fn=lambda *a:dict(status="BOUNDED_BATCH_COMPLETE",requests=1,results=[]),
                ingest_fn=lambda *a,**k:{"cash":{"rejected":[],"supplement_conflicts":1}})
            self.assertEqual(result["status"],"IMPORT_REVIEW_REQUIRED")
            self.assertEqual(result["batches"][0]["supplement_conflicts"],1)
