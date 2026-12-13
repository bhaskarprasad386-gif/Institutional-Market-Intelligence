import unittest
from scripts.nse.positional_sector import snapshot, classify, stock_candidates, forward_outcome, summarize_outcomes, rotation_watch

def make_history():
    syms=[f"S{i}" for i in range(40)]
    cash=[]
    fo=[]
    for i in range(26):
        row={}
        for j,s in enumerate(syms):
            p=100*(1-.003*min(i,20))*(1+.015*max(i-20,0)) if j<6 else 100
            row[s]=dict(close=p,volume=150 if i>=21 else 100,delivery=90 if i>=21 else 40)
        cash.append(row)
    for i in range(6):
        fo.append({s:dict(oi=1000+i*10,oi_pct=100*((1000+i*10)/(990+i*10)-1),
                          expiry_set=("2026-12-29","2027-01-25"),near_delta=10,deferred_delta=0,basis=1,
                          contract_oi={"2026-12-29":dict(oi=800+i*10,delta=10,lot=100),"2027-01-25":dict(oi=200,delta=0,lot=100)})
                   for s in syms})
    return cash,fo,{s:("A" if i<6 else "B" if i<22 else "C") for i,s in enumerate(syms)}

class SectorRotationTests(unittest.TestCase):
    def test_emerging_phase_and_rank(self):
        cash,fo,m=make_history()
        sectors,f=snapshot(m,cash,fo)
        x=sectors["A"]
        self.assertEqual(x["relative5_rank"],1)
        self.assertGreater(x["acceleration"],0)
        self.assertEqual(x["breadth5"],1)
        self.assertEqual(x["confirmation"],"SUPPORTED")
        self.assertEqual(x["covered"],6)
        self.assertGreaterEqual(x["rank_improvement"],0)
        self.assertEqual(set(f),set(fo[-1]))

    def test_phase_classification(self):
        x=dict(relative={5:2,10:1,20:-1},acceleration=2,breadth5=.8,above20=.7)
        self.assertEqual(classify(x),"EMERGING")
        self.assertEqual(classify(dict(x,relative={5:2,10:1,20:3})),"LEADING")
        self.assertEqual(classify(dict(x,relative={5:-2,10:1,20:3},acceleration=-2,breadth5=.2)),"WEAKENING")
        self.assertEqual(classify(dict(x,relative={5:-2,10:-1,20:-3},acceleration=-2,breadth5=.2)),"LAGGING")

    def test_no_membership_means_no_sector(self):
        cash,fo,_=make_history()
        sectors,_=snapshot({},cash,fo)
        self.assertEqual(sectors,{})

    def test_coverage_and_missing_positioning(self):
        cash,fo,m=make_history()
        for s in ("S0","S1","S2"):
            cash[0].pop(s)
        sectors,_=snapshot(m,cash,fo)
        self.assertNotIn("A",sectors)
        cash,fo,m=make_history()
        for day in fo:
            for s in ("S0","S1","S2","S3"):
                day[s]["expiry_set"]=()
        sectors,_=snapshot(m,cash,fo)
        self.assertEqual(sectors["A"]["confirmation"],"INSUFFICIENT_DATA")

    def test_candidate_requires_confirmed_sector_and_stock(self):
        features={f"S{i}":dict(returns={5:2},oi5=3,oi_positive_days=4,
                                delivery_value_ratio=1.3,delivery_share_pp=5) for i in range(6)}
        x=dict(phase="EMERGING",confirmation="SUPPORTED",symbols=list(features))
        self.assertEqual(len(list(stock_candidates({"A":x},features))),6)
        self.assertEqual(list(stock_candidates({"A":dict(x,confirmation="UNCONFIRMED")},features)),[])

    def test_forward_cohort_does_not_admit_new_names(self):
        features={f"S{i}":{} for i in range(10)}
        sector={"symbols":list(features)[:5]}
        a={s:dict(close=100) for s in features}
        b={s:dict(close=104 if i<5 else 100) for i,s in enumerate(features)}
        b["NEW"]=dict(close=10000)
        r=forward_outcome(sector,features,a,b)
        self.assertAlmostEqual(r["sector_return"],4)
        self.assertAlmostEqual(r["relative_return"],2)
        self.assertIsNone(forward_outcome(sector,features,a,b,[a,{},b]))

    def test_outcomes_report_count_not_certification(self):
        r=summarize_outcomes([dict(phase="EMERGING",date="2026-12-01",relative10=2,relative15=-1)])
        self.assertEqual(r["EMERGING"]["n"],1)
        self.assertEqual(r["EMERGING"]["outperform15_pct"],0)

    def test_rotation_watch_not_directional_certification(self):
        x=dict(phase="NEUTRAL",relative={5:2},acceleration=2,rank_improvement=3,breadth5=.8)
        self.assertEqual(rotation_watch(x),"REACCELERATION_WATCH")
        self.assertEqual(rotation_watch(dict(x,phase="LEADING")),"LEADER_ACCELERATING")
        self.assertEqual(rotation_watch(dict(x,phase="LEADING",acceleration=-1)),"LEADER_FADING")
        self.assertEqual(rotation_watch(dict(x,breadth5=.2)),"NO_CLEAR_ROTATION")

    def test_lot_changes_withhold_oi_but_preserve_price_strength(self):
        cash,fo,m=make_history()
        for symbol in ("S0","S1","S2","S3"):
            fo[-1][symbol]["contract_oi"]["2026-12-29"]["lot"]=200
        sectors,features=snapshot(m,cash,fo)
        self.assertEqual(sectors["A"]["confirmation"],"INSUFFICIENT_DATA")
        self.assertNotIn("oi5",features["S0"])
        self.assertIn("returns",features["S0"])
