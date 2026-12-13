import unittest,tempfile,json,hashlib
from pathlib import Path
from scripts.nse.positional_intelligence_archive import build,persist,capture,REQUIRED

DAY="2026-12-11"
NOW="2026-12-11T13:35:00+00:00"
KEY="a"*64

def fixtures():
    sector=dict(market_date=DAY,membership_key=KEY,membership_mode="CURRENT_FO_CLASSIFICATION_PREVIEW",
        sectors={"A":{"symbols":["S"]}},stock_rollover={"sectors":{"A":[dict(symbol="S",expiry="2026-12-29",roll_percentile=80,cost_percentile=82,roll_percentile_change=10)]}})
    options=dict(market_date=DAY,membership_key=KEY,membership_mode=sector["membership_mode"],
        status="RESEARCH_ONLY",source_sha256="b"*64,source_observed_at="2026-12-11T13:30:00+00:00",
        stocks={"S":dict(expiry="2026-12-29",paired_strikes=5,lot_comparable=True,pcr_change=.1,oi_pcr=1.2,
            put_oi_change_pct=4,call_oi_change_pct=-2,atm_iv_pct=25,iv_model="BLACK76_EOD_ESTIMATE",wing_skew_vol_points=2,
            iv_term_slope_vol_points=-1,rows=[{"raw":1}])})
    manifest=dict(status="DEGRADED_RESEARCH",market_date=DAY,hashes={p:"c"*64 for p in (*REQUIRED,"nse-cash-delivery/"+DAY+".json")})
    return sector,options,manifest

class IntelligenceArchiveTests(unittest.TestCase):
    def test_compact_allowlist_and_expiry_alignment(self):
        s,o,m=fixtures()
        r,status=build(s,o,m,NOW)
        self.assertEqual(status,"READY")
        self.assertEqual(r["stocks"]["S"]["rollover"]["roll_percentile"],80)
        self.assertNotIn("rows",r["stocks"]["S"])
        self.assertFalse(r["production_certified"])
        s["stock_rollover"]["sectors"]["A"][0]["expiry"]="2027-01-28"
        self.assertIsNone(build(s,o,m,NOW)[0]["stocks"]["S"]["rollover"])
    def test_no_backdate_or_future_source(self):
        s,o,m=fixtures()
        self.assertEqual(build(s,o,m,"2026-12-12T13:30:00+00:00")[1],"NOT_CURRENT_MARKET_DATE")
        o["source_observed_at"]="2026-12-11T14:30:00+00:00"
        self.assertEqual(build(s,o,m,NOW)[1],"SOURCE_OBSERVATION_DATE_MISMATCH")
    def test_missing_provenance_cohort_and_quality(self):
        s,o,m=fixtures()
        o["source_sha256"]=None
        self.assertEqual(build(s,o,m,NOW)[1],"MISSING_SOURCE_DIGEST")
        s,o,m=fixtures()
        o["membership_key"]="d"*64
        self.assertEqual(build(s,o,m,NOW)[1],"OPTIONS_COHORT_MISMATCH")
        s,o,m=fixtures()
        o["stocks"]["S"]["lot_comparable"]=False
        self.assertEqual(build(s,o,m,NOW)[1],"NO_QUALITY_MATCHED_STOCKS")
    def test_first_successful_observation_immutable(self):
        s,o,m=fixtures()
        r,_=build(s,o,m,NOW)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            self.assertEqual(persist(folder,r),"STORED")
            old=(folder/(DAY+".json")).read_bytes()
            r["stocks"]["S"]["pcr_change"]=99
            self.assertEqual(persist(folder,r),"FIRST_OBSERVATION_PRESERVED")
            self.assertEqual((folder/(DAY+".json")).read_bytes(),old)
    def test_authorization_and_actual_hashes(self):
        s,o,m=fixtures()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"public"/"data";root.mkdir(parents=True)
            archive=Path(tmp)/"private"
            self.assertEqual(capture(root,archive,NOW)["status"],"DISABLED_STORAGE_AUTHORIZATION_REQUIRED")
            self.assertFalse(archive.exists())
            with self.assertRaises(ValueError):capture(root,root/"history",NOW,True)
            for p,data in zip((*REQUIRED,"nse-cash-delivery/"+DAY+".json"),(s,o,{}, {},{})):
                file=root/p;file.parent.mkdir(parents=True,exist_ok=True)
                raw=json.dumps(data).encode();file.write_bytes(raw)
                m["hashes"][p]=hashlib.sha256(raw).hexdigest()
            (root/"sector-eod-readiness.json").write_text(json.dumps(m))
            self.assertEqual(capture(root,archive,NOW,True)["status"],"STORED")
            (root/REQUIRED[0]).write_text("{}")
            self.assertEqual(capture(root,archive,NOW,True)["status"],"MANIFEST_HASH_MISMATCH")
