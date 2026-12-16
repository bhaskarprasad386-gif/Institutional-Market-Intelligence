import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from positional_rsi import weekly_engine_matches,crossing_levels,LEGACY_ENGINES,RSI35_ENGINES,RESEARCH_ENGINES
from positional_trade_ledger import register
from replay_positional_parity import ENGINES,key
from fresh_positional_backtest import compare_threshold_families,summarize

class Rsi35Tests(unittest.TestCase):
    def test_separate_crossing_and_exact_boundary(self):
        rs={"5":1,"20":1,"60":1}
        self.assertEqual([n for n,_ in weekly_engine_matches(36,34,rs)],list(RSI35_ENGINES[:4])+["RSI35_RS5_RS20_RS60"])
        self.assertEqual([n for n,_ in weekly_engine_matches(34,29,rs)],list(LEGACY_ENGINES[:4])+["RSI30_RS5_RS20_RS60"])
        self.assertEqual(weekly_engine_matches(35,35,rs),[])
        self.assertEqual(weekly_engine_matches(34,33,rs),[])
        self.assertEqual(weekly_engine_matches(34,36,rs),[])
        self.assertEqual(weekly_engine_matches(35,34.999,{"20":None}),[("RSI35_WATCH",35)])
        self.assertEqual(crossing_levels(36,34),[])
    def test_sector_filters_and_joint_cross(self):
        matches=weekly_engine_matches(41,29,{"5":-1,"20":2,"60":3})
        self.assertEqual(set(n for n,_ in matches),{"RSI30_WATCH","RSI30_RS20","RSI30_RS20_RS60","RSI35_WATCH","RSI35_RS20","RSI35_RS20_RS60"})
        self.assertEqual(weekly_engine_matches(36,34,{"5":2,"20":0,"60":3}),[("RSI35_WATCH",35)])
    def test_watch_excluded_and_same_day_dedup(self):
        d="2026-12-11"
        def match(n):
            return {"strategy":n,"confirmationDate":d,"signalId":n}
        prev={"schemaVersion":1,"ordersEnabled":False,"entries":{}}
        row={"symbol":"X","status":"SETUP","matches":[match("RSI30_WATCH"),match("RSI35_WATCH"),match("RSI30_RS20"),match("RSI35_RS20")]}
        entries=register(prev,{"marketDate":d,"rows":[row]})
        self.assertEqual(len(entries),1)
        self.assertEqual(entries["X:"+d]["strategies"],["RSI30_RS20","RSI35_RS20"])
        self.assertEqual(entries["X:"+d]["experimentalStrategies"],["RSI35_RS20"])
        row["matches"]=[match("RSI35_WATCH")]
        self.assertEqual(register(prev,{"marketDate":d,"rows":[row]}),{})
    def test_legacy_parity_scope_unchanged(self):
        self.assertEqual(ENGINES,LEGACY_ENGINES)
        self.assertEqual(len(RESEARCH_ENGINES),12)
        self.assertEqual(set(summarize({},"2026-12-11")),set(RESEARCH_ENGINES))
    def test_comparison_overlap(self):
        old,new=LEGACY_ENGINES[1],RSI35_ENGINES[1]
        d="2026-01-02"
        obs={key(old,"X",d,d,30):{},key(new,"X",d,d,35):{},key(new,"Y",d,d,35):{}}
        x=compare_threshold_families(obs,"2026-12-11")[1]
        self.assertEqual(x["overlapBySymbolSignalConfirmation"],{"shared":1,"legacyOnly":0,"rsi35Only":1})
        self.assertEqual(x["cohorts"]["rsi35Only"][new]["signals"],1)

    def test_actual_evaluate_scope_and_week_completion(self):
        from unittest.mock import patch
        from datetime import date,timedelta
        from positional_rsi import evaluate
        start=date(2025,1,3)
        dates=[(start+timedelta(weeks=i)).isoformat() for i in range(70)]
        asof=dates[-2]
        cash=[{"tradeDate":d,"closePrice":100} for d in dates[:-1]]
        review={"source":"test","verifiedFrom":dates[0],"verifiedThrough":asof,"sectorIndex":"SECTOR","actions":[]}
        indices={"NIFTY 50":{d:100 for d in dates},"SECTOR":{d:100+i for i,d in enumerate(dates)}}
        with patch("positional_rsi.wilder",return_value=[50]*53+[36,34]):
            a=evaluate({"symbol":"X"},cash,dates,indices,review,asof,{})
            b=evaluate({"symbol":"X"},cash,dates,indices,review,asof,{},include_rsi35=False)
        self.assertIn("RSI35_RS20",a["strategies"])
        self.assertFalse(any(s.startswith("RSI35_") for s in b["strategies"]))
        self.assertEqual(b["status"],"NO_SETUP")
