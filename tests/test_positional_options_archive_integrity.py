import json,tempfile,unittest
from pathlib import Path
from scripts.nse.import_positional_archives import ingest,validated_option_rows
from scripts.nse.positional_recovery_plan import option_inventory
DAY="2026-12-11"
FO="INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,OPEN,HIGH,LOW,CLOSE,SETTLE_PR,CONTRACTS,OPEN_INT,CHG_IN_OI,TIMESTAMP\nFUTSTK,ABC,29-Dec-2026,0,XX,100,103,99,101,101,500,1000,10,11-Dec-2026\nOPTSTK,ABC,29-Dec-2026,100,CE,3,4,2,3,3,100,200,10,11-Dec-2026\nOPTSTK,ABC,29-Dec-2026,100,PE,3,4,2,3,3,100,210,10,11-Dec-2026\n"
def row():
    return dict(symbol="ABC",tradeDate=DAY,expiryDate="2026-12-29",instrumentType="OPTSTK",optionType="CE",strike=100,openInterest=200)
class OptionsArchiveIntegrityTests(unittest.TestCase):
    def test_invalid_records_not_counted_as_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/"nse-options-history";folder.mkdir()
            p=folder/(DAY+".json")
            for rows,count in [([row(),row()],2),([dict(row(),openInterest=-1)],1),([dict(row(),expiryDate="2026-12-10")],1),([dict(row(),instrumentType="OPTIDX")],1),([row()],2)]:
                p.write_text(json.dumps(dict(marketDate=DAY,rows=rows,rowCount=count)))
                self.assertEqual(option_inventory(root,[DAY]),(set(),[DAY]))
            p.write_text(json.dumps(dict(marketDate=DAY,rows=[row()],rowCount=1)))
            self.assertEqual(option_inventory(root,[DAY]),({DAY},[]))
    def test_raw_comparison_preserves_conflicting_or_truncated_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"raw";(source/"fo").mkdir(parents=True)
            (source/"fo"/(DAY+".csv")).write_text(FO)
            target=root/"private"
            self.assertEqual(ingest(source,target)["nse-options-history"]["imported"],1)
            self.assertEqual(ingest(source,target)["nse-options-history"]["rejected"],[])
            p=target/"nse-options-history"/(DAY+".json")
            record=json.loads(p.read_text());record["rows"].pop();record["rowCount"]=1
            p.write_text(json.dumps(record));old=p.read_bytes()
            r=ingest(source,target)["nse-options-history"]
            self.assertEqual(len(r["rejected"]),1)
            self.assertEqual(p.read_bytes(),old)
            p.write_text("corrupt")
            self.assertEqual(len(ingest(source,target)["nse-options-history"]["rejected"]),1)
            self.assertEqual(p.read_text(),"corrupt")
