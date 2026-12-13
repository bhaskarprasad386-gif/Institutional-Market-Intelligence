import unittest
from unittest.mock import patch
from datetime import date,timedelta
from scripts.nse.positional_early_accumulation import setup,run,ARMS

def rows(price):
    closes=[90+i*.5 for i in range(20)]+[99.5,100,99.7,99.4,99.6,price]
    return [dict(close=p,volume=1000,delivery=400 if i<21 else 700) for i,p in enumerate(closes)]

class EarlyAccumulationTests(unittest.TestCase):
    def test_pre_and_trigger_use_same_frozen_pivot(self):
        a=setup(rows(99.8));b=setup(rows(100.5))
        self.assertEqual(a["state"],"PRE")
        self.assertEqual(b["state"],"TRIGGER")
        self.assertEqual(a["pivot"],b["pivot"])
        self.assertEqual(a["compression_pct"],b["compression_pct"])
    def test_no_chase_or_missing_delivery(self):
        self.assertIsNone(setup(rows(102)))
        x=rows(100.5);x[-1]["delivery"]=None
        self.assertIsNone(setup(x))
    @patch("scripts.nse.positional_early_accumulation.profiles")
    @patch("scripts.nse.positional_early_accumulation.common_contract_features")
    @patch("scripts.nse.positional_early_accumulation.setup")
    def test_independent_arms_and_boundary(self,g,f,p):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(150)]
        g.return_value={"state":"PRE"}
        f.return_value=({"oi_change5_pct":3,"oi_positive_days":4},"OK")
        p.return_value={day:{"S":dict(roll_percentile=80,cost_percentile=80,cost=1)} for day in days}
        cash=[{"S":{"close":100}} for _ in days]
        futures=[{"S":{}} for _ in days]
        r=run(days,cash,futures,{},[])
        v=r["splits"]["development"]["variants"]
        self.assertGreater(v[ARMS[0]]["n"],0)
        self.assertEqual(v[ARMS[0]],v[ARMS[2]])
        self.assertEqual(v[ARMS[1]]["n"],0)
        self.assertAlmostEqual(v[ARMS[0]]["net15"],-.3)
        changed=run(days,cash,futures,{},[{"symbol":"S","date":days[30]}])
        self.assertGreater(changed["splits"]["development"]["counts"]["action_boundary"],0)
        self.assertFalse(r["production_certified"])
    @patch("scripts.nse.positional_early_accumulation.setup",return_value={"state":"TRIGGER"})
    @patch("scripts.nse.positional_early_accumulation.common_contract_features",return_value=(None,"MISSING"))
    def test_missing_oi_is_not_confirmation(self,f,g):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(150)]
        r=run(days,[{"S":{"close":100}} for _ in days],[{"S":{}} for _ in days],{},[])
        for split in r["splits"].values():
            self.assertEqual(split["counts"]["cash_setup"],split["counts"]["oi_unconfirmed"])
            self.assertTrue(all(x["n"]==0 for x in split["variants"].values()))


from scripts.nse.positional_early_accumulation import (
    breakout_guard, persistent_rollover, next_close_guard, GUARDED_ARMS
)

def guarded_fixture():
    cash=rows(100.5)
    cash[-1]["volume"]=1500
    cash[-1]["delivery"]=1000
    keys=["A","B"]
    fo=[{"contract_oi":{k:{"oi":100+i} for k in keys}} for i in range(6)]
    return cash,setup(cash),{"common_expiries":keys},fo

def roll_profile(**updates):
    return dict({"expiry":"2026-01-27","bucket":"6_12","roll_percentile":85,
                 "cost_percentile":80,"cost":.4},**updates)

class BreakoutGuardTests(unittest.TestCase):
    def test_signal_guard_fresh_participation(self):
        cash,g,f,fo=guarded_fixture()
        self.assertEqual(breakout_guard(cash,g,f,fo),"PASS")
        cash[-1]["volume"]=1000
        cash[-1]["delivery"]=700
        self.assertEqual(breakout_guard(cash,g,f,fo),"NO_TRIGGER_TURNOVER_EXPANSION")

    def test_weak_breakout_and_oi_fade(self):
        cash,g,f,fo=guarded_fixture()
        cash[-1]["close"]=100.1
        self.assertEqual(breakout_guard(cash,g,f,fo),"WEAK_OR_EXTENDED_BREAKOUT")
        cash[-1]["close"]=100.5
        fo[-1]["contract_oi"]["A"]["oi"]=100
        self.assertEqual(breakout_guard(cash,g,f,fo),"TRIGGER_OI_NOT_EXPANDING")
        del fo[-1]["contract_oi"]["B"]
        self.assertEqual(breakout_guard(cash,g,f,fo),"MISSING_COMMON_OI")

    def test_persistence_requires_three_matching_profiles(self):
        p=roll_profile()
        self.assertEqual(persistent_rollover([p,p,p]),"PASS")
        self.assertEqual(persistent_rollover([p,None,p]),"MISSING_ROLLOVER_HISTORY")
        self.assertEqual(persistent_rollover([p,p,roll_profile(expiry="2026-02-24")]),"ROLLOVER_REGIME_CHANGED")
        self.assertEqual(persistent_rollover([p,p,roll_profile(bucket="0_5")]),"ROLLOVER_REGIME_CHANGED")
        self.assertEqual(persistent_rollover([p,roll_profile(cost_percentile=60),p]),"WEAK_OR_INVALID_ROLLOVER")

    def test_next_close_guard_never_accepts_lost_pivot_or_chase(self):
        g={"pivot":100}
        self.assertEqual(next_close_guard(g,100.5,False),"PASS")
        self.assertEqual(next_close_guard(g,99.9,False),"BREAKOUT_LOST")
        self.assertEqual(next_close_guard(g,103,False),"ENTRY_OVEREXTENDED")
        self.assertEqual(next_close_guard(g,100.5,True),"ACTION_BOUNDARY")
        self.assertEqual(next_close_guard(g,None,False),"MISSING_ENTRY")

    @patch("scripts.nse.positional_early_accumulation.breakout_guard",return_value="PASS")
    @patch("scripts.nse.positional_early_accumulation.profiles")
    @patch("scripts.nse.positional_early_accumulation.common_contract_features")
    @patch("scripts.nse.positional_early_accumulation.setup",return_value={"state":"TRIGGER","pivot":100})
    def test_guarded_arms_are_independent_and_hold_veto_does_not_remove_baseline(self,g,f,p,b):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(150)]
        f.return_value=({"oi_change5_pct":3,"oi_positive_days":4},"OK")
        p.return_value={d:{"S":roll_profile()} for d in days}
        cash=[{"S":{"close":99}} for _ in days]
        future=[{"S":{}} for _ in days]
        result=run(days,cash,future,{},[])
        dev=result["splits"]["development"]
        self.assertGreater(dev["variants"][ARMS[1]]["n"],0)
        self.assertGreater(dev["guarded_variants"][GUARDED_ARMS[0]]["n"],0)
        self.assertGreater(dev["guarded_variants"][GUARDED_ARMS[1]]["n"],0)
        self.assertEqual(dev["guarded_variants"][GUARDED_ARMS[2]]["n"],0)
        self.assertEqual(dev["guarded_variants"][GUARDED_ARMS[3]]["n"],0)
        self.assertGreater(dev["counts"]["next_close_guard_BREAKOUT_LOST"],0)
        for row in cash:row["S"]["close"]=101
        dev=run(days,cash,future,{},[])["splits"]["development"]
        self.assertGreater(dev["guarded_variants"][GUARDED_ARMS[3]]["n"],0)


from scripts.nse.positional_early_accumulation import (
    rotation_context, rotation_features, pcr_context, SECTOR_ARMS
)

class SectorAccumulationTests(unittest.TestCase):
    def cohort(self):
        features={f"M{i}":dict(ret5=0,previous5=0,ret20=0,delivery=False)
                  for i in range(30)}
        features.update({f"P{i}":dict(ret5=2,previous5=-1,ret20=-2,delivery=True)
                         for i in range(4)})
        features["S"]=dict(ret5=3,previous5=0,ret20=0,delivery=True)
        membership={s:"A" for s in ["S","P0","P1","P2","P3"]}
        return features,membership

    def test_emerging_leave_one_out_and_no_self_confirmation(self):
        f,m=self.cohort()
        a,status=rotation_context("S",f,m,f)
        self.assertEqual(status,"OK")
        self.assertEqual(a["phase"],"EMERGING")
        self.assertEqual(a["peer_count"],4)
        self.assertEqual(a["stock_relative5"],1)
        f["S"]["ret5"]=100
        b,_=rotation_context("S",f,m,f)
        self.assertEqual(a["relative5"],b["relative5"])
        self.assertEqual(a["acceleration"],b["acceleration"])

    def test_fading_sector_even_with_strong_candidate(self):
        f,m=self.cohort()
        for s in ("P0","P1","P2","P3"):
            f[s].update(ret5=-1,previous5=2,ret20=3)
        a,_=rotation_context("S",f,m,f)
        self.assertEqual(a["phase"],"FADING")

    def test_missing_mapping_and_peer_coverage_are_not_neutral(self):
        f,m=self.cohort()
        self.assertEqual(rotation_context("S",f,{},f)[1],"MISSING_MEMBERSHIP")
        universe=dict(f,P4={},P5={},P6={})
        m.update({s:"A" for s in ("P4","P5","P6")})
        self.assertEqual(rotation_context("S",f,m,universe)[1],"INSUFFICIENT_PEERS")

    def test_action_boundary_excludes_feature_history(self):
        window=[{"S":r,"T":r} for r in rows(99.8)]
        f=rotation_features(window,["S","T"],"2025-01-01","2025-02-01",
                            {"S":{"2025-01-15"}})
        self.assertNotIn("S",f)
        self.assertIn("T",f)

    def test_pcr_missing_neutral_support_conflict(self):
        self.assertEqual(pcr_context(None),"MISSING")
        self.assertEqual(pcr_context({"pcr_change":float("nan"),"put_oi_change_pct":3,"call_oi_change_pct":0}),"MISSING")
        self.assertEqual(pcr_context(dict(pcr_change=.06,put_oi_change_pct=4,call_oi_change_pct=0)),"SUPPORTIVE")
        self.assertEqual(pcr_context(dict(pcr_change=-.06,put_oi_change_pct=0,call_oi_change_pct=4)),"OPPOSING")
        self.assertEqual(pcr_context(dict(pcr_change=0,put_oi_change_pct=4,call_oi_change_pct=4)),"NEUTRAL")

    @patch("scripts.nse.positional_early_accumulation.rotation_features")
    @patch("scripts.nse.positional_early_accumulation.profiles")
    @patch("scripts.nse.positional_early_accumulation.common_contract_features")
    @patch("scripts.nse.positional_early_accumulation.setup")
    def test_sector_arms_require_dated_mapping_and_matched_options(self,g,oi,p,rf):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(150)]
        f,m=self.cohort()
        rf.return_value=f
        g.return_value={"state":"PRE"}
        oi.return_value=({"oi_change5_pct":3,"oi_positive_days":4},"OK")
        p.return_value={d:{"S":roll_profile()} for d in days}
        cash=[{"S":{"close":100}} for _ in days]
        # Only S has cash outcomes; mocked context represents valid peer history.
        future=[{s:{} for s in f} for _ in days]
        result=run(days,cash,future,{},[],memberships={d:m for d in days})
        dev=result["splits"]["development"]
        self.assertGreater(dev["sector_variants"][SECTOR_ARMS[0]]["n"],0)
        self.assertGreater(dev["sector_variants"][SECTOR_ARMS[5]]["n"],0)
        self.assertEqual(dev["sector_variants"][SECTOR_ARMS[6]]["n"],0)
        options=[{"S":dict(pcr_change=.1,put_oi_change_pct=4,call_oi_change_pct=0)} for _ in days]
        dev=run(days,cash,future,{},[],memberships={d:m for d in days},option_days=options)["splits"]["development"]
        self.assertGreater(dev["sector_variants"][SECTOR_ARMS[6]]["n"],0)
        dev=run(days,cash,future,{},[],option_days=options)["splits"]["development"]
        self.assertTrue(all(v["n"]==0 for v in dev["sector_variants"].values()))


from scripts.nse.positional_early_accumulation import migration_context,MIGRATION_ARMS

class CapitalMigrationTests(unittest.TestCase):
    def cohort(self):
        f={f"M{i}":dict(ret5=0,previous5=0,ret20=0,delivery=False) for i in range(30)}
        m={}
        for i in range(4):
            f[f"R{i}"]=dict(ret5=2,previous5=-1,ret20=-2,delivery=True)
            f[f"D{i}"]=dict(ret5=-2,previous5=2,ret20=3,delivery=False)
            m[f"R{i}"]="RECEIVER"
            m[f"D{i}"]="DONOR"
        f["S"]=dict(ret5=3,previous5=0,ret20=0,delivery=True)
        m["S"]="RECEIVER"
        old={s:roll_profile(roll_percentile=70) for s in m if s!="S"}
        now={s:roll_profile(roll_percentile=80 if s.startswith("R") else 60) for s in old}
        return f,m,old,now

    def test_matched_pair_and_independent_rollover(self):
        f,m,old,now=self.cohort()
        x,status=migration_context("S",f,m,f,now,old)
        self.assertEqual(status,"OK")
        self.assertEqual((x["receiver"],x["donor"]),("RECEIVER","DONOR"))
        self.assertEqual(x["delivery_divergence"],1)
        self.assertTrue(x["rollover_aligned"])
        x,status=migration_context("S",f,m,f,{},old)
        self.assertEqual(status,"OK")
        self.assertFalse(x["rollover_covered"])
        self.assertFalse(x["rollover_aligned"])

    def test_expiry_change_does_not_confirm_migration(self):
        f,m,old,now=self.cohort()
        for i in range(4):now[f"D{i}"]["expiry"]="2026-02-24"
        x,_=migration_context("S",f,m,f,now,old)
        self.assertFalse(x["rollover_covered"])
        self.assertFalse(x["rollover_aligned"])

    def test_candidate_exclusion_and_no_donor(self):
        f,m,old,now=self.cohort()
        x,_=migration_context("S",f,m,f,now,old)
        f["S"]["ret5"]=100
        y,_=migration_context("S",f,m,f,now,old)
        self.assertEqual(x,y)
        for i in range(4):f[f"D{i}"]["previous5"]=-1
        self.assertEqual(migration_context("S",f,m,f,now,old)[1],"NO_FADING_SECTOR")

    @patch("scripts.nse.positional_early_accumulation.rotation_features")
    @patch("scripts.nse.positional_early_accumulation.profiles")
    @patch("scripts.nse.positional_early_accumulation.common_contract_features")
    @patch("scripts.nse.positional_early_accumulation.setup",return_value={"state":"PRE"})
    def test_pre_breakout_pair_arms_and_missing_rollover(self,g,oi,p,rf):
        days=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(150)]
        f,m,old,now=self.cohort()
        rf.return_value=f
        oi.return_value=({"oi_change5_pct":3,"oi_positive_days":4},"OK")
        p.return_value={}
        cash=[{"S":{"close":100}} for _ in days]
        futures=[{s:{} for s in f} for _ in days]
        result=run(days,cash,futures,{},[],memberships={d:m for d in days})
        v=result["splits"]["development"]["migration_variants"]
        self.assertGreater(v[MIGRATION_ARMS[0]]["n"],0)
        self.assertGreater(v[MIGRATION_ARMS[1]]["n"],0)
        self.assertEqual(v[MIGRATION_ARMS[2]]["n"],0)
        g.return_value={"state":"TRIGGER","pivot":100}
        v=run(days,cash,futures,{},[],memberships={d:m for d in days})["splits"]["development"]["migration_variants"]
        self.assertTrue(all(x["n"]==0 for x in v.values()))
