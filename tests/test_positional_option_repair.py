import hashlib,json,tempfile,unittest
from pathlib import Path
from scripts.nse.positional_option_repair import repair
from scripts.nse.positional_recovery_plan import option_inventory
DAY="2026-12-11"
FO="INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,OPEN,HIGH,LOW,CLOSE,SETTLE_PR,CONTRACTS,OPEN_INT,CHG_IN_OI,TIMESTAMP\nOPTSTK,ABC,29-Dec-2026,100,CE,3,4,2,3,3,100,200,10,11-Dec-2026\nOPTSTK,ABC,29-Dec-2026,100,PE,3,4,2,3,3,100,210,10,11-Dec-2026\n"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fixture(w):
    (w/"raw/fo").mkdir(parents=True);(w/"normalized/nse-options-history").mkdir(parents=True);(w/"reports").mkdir()
    raw=w/"raw/fo"/(DAY+".csv");raw.write_text(FO)
    dest=w/"normalized/nse-options-history"/(DAY+".json");dest.write_text("corrupt")
    return raw,dest
class OptionRepairTests(unittest.TestCase):
    def test_hash_pinned_repair_preserves_original(self):
        with tempfile.TemporaryDirectory() as d:
            w=Path(d);raw,dest=fixture(w);old=sha(dest)
            r=repair(w,raw,DAY,old,sha(raw),True)
            self.assertEqual(r["status"],"REPAIRED_RESEARCH_ONLY")
            self.assertEqual(r["requests"],0)
            self.assertEqual(r["rows"],2)
            self.assertEqual((w/"reports/options-repair-originals"/(DAY+"-"+old+".bin")).read_text(),"corrupt")
            self.assertEqual(json.loads(dest.read_text())["replacedSha256"],old)
            self.assertEqual(option_inventory(w/"normalized",[DAY]),({DAY},[]))
            self.assertEqual(repair(w,raw,DAY,sha(dest),sha(raw),True)["status"],"NO_REPAIR_REQUIRED")
    def test_authorization_and_hashes_checked_before_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            w=Path(d);raw,dest=fixture(w)
            for old,source,auth in [(sha(dest),sha(raw),False),("a"*64,sha(raw),True),(sha(dest),"a"*64,True)]:
                with self.assertRaises(ValueError):repair(w,raw,DAY,old,source,auth)
                self.assertEqual(dest.read_text(),"corrupt")
                self.assertFalse((w/"reports/options-repair-originals").exists())
    def test_wrong_day_and_invalid_source_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            w=Path(d);raw,dest=fixture(w)
            with self.assertRaises(ValueError):repair(w,raw,"2026-12-10",sha(dest),sha(raw),True)
            raw.write_text("invalid")
            with self.assertRaises(ValueError):repair(w,raw,DAY,sha(dest),sha(raw),True)
            self.assertEqual(dest.read_text(),"corrupt")
