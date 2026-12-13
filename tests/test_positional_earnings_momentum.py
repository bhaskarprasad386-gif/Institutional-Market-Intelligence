import unittest
from scripts.nse.positional_earnings_momentum import actuals,revisions,build
NOW="2026-12-13T12:00:00+00:00"
PUB="2026-12-10T10:00:00+00:00"
MEM={"A":"TECH"}
def filing(start,end,revenue,profit,eps,**changes):
    r=dict(symbol="A",basis="consolidated",currency="INR",period_start=start,period_end=end,
        period_column="EXPLICIT_QUARTER",status="EXTRACTED_ACTUALS_REVIEW_REQUIRED",
        source_url="https://nsearchives.nseindia.com/corporate/ixbrl/EXAMPLE_iXBRL_WEB.html",
        source_sha256="a"*64,published_at=PUB,observed_at=NOW,
        revenue_inr=revenue,profit_inr=profit,eps_inr=eps)
    r.update(changes)
    return r
def revision(source="JEFFERIES",**changes):
    r=dict(symbol="A",source=source,source_url="https://example.com/public-fact",
        published_at=PUB,observed_at=NOW,metric="EPS",period="FY27",unit="INR",
        kind="EPS_REVISION",rights="PUBLIC_FACTS",verified=True,old=10,new=12)
    r.update(changes)
    return r
class EarningsMomentumTests(unittest.TestCase):
    def test_matched_quarters_and_acceleration(self):
        rows=[filing("2026-07-01","2026-09-30",150,30,3),
              filing("2025-07-01","2025-09-30",100,20,2),
              filing("2026-04-01","2026-06-30",120,18,1.8),
              filing("2025-04-01","2025-06-30",100,15,1.5)]
        a=actuals(rows,MEM,NOW)["stocks"]["A"]["consolidated"]
        self.assertEqual(a["status"],"REVIEW_REQUIRED_COMPARISON")
        self.assertAlmostEqual(a["metrics"]["revenue_inr"]["acceleration_pp"],30)
        self.assertAlmostEqual(a["metrics"]["eps_inr"]["yoy_pct"],50)
    def test_basis_and_missing_comparison(self):
        rows=[filing("2026-07-01","2026-09-30",150,30,3),
              filing("2025-07-01","2025-09-30",100,20,2,basis="standalone")]
        a=actuals(rows,MEM,NOW)["stocks"]["A"]["consolidated"]
        self.assertEqual(a["status"],"MISSING_COMPARABLE_QUARTER")
        self.assertIsNone(a["metrics"]["revenue_inr"]["yoy_pct"])
    def test_negative_baseline_and_turnaround(self):
        rows=[filing("2026-07-01","2026-09-30",150,30,3),
              filing("2025-07-01","2025-09-30",100,-20,-2)]
        p=actuals(rows,MEM,NOW)["stocks"]["A"]["consolidated"]["metrics"]["profit_inr"]
        self.assertIsNone(p["yoy_pct"])
        self.assertEqual(p["yoy_absolute_change"],50)
        self.assertEqual(p["yoy_profitability_transition"],"LOSS_TO_PROFIT")
    def test_future_and_conflict(self):
        a=filing("2026-07-01","2026-09-30",150,30,3)
        b=dict(a,revenue_inr=160)
        result=actuals([a,b],MEM,NOW)
        self.assertEqual(result["conflicting_quarters"],1)
        self.assertEqual(result["stocks"]["A"]["consolidated"]["status"],"CONFLICTING_QUARTER")
        result=actuals([dict(a,observed_at="2026-12-14T00:00:00Z")],MEM,NOW)
        self.assertEqual(result["rejected"],1)
        self.assertFalse(result["stocks"])
    def test_broker_alias_dedup_and_same_period(self):
        r=revisions([revision("JP Morgan"),revision("JPMORGAN")],MEM,NOW)["stocks"]["A"]
        self.assertEqual(r[0]["status"],"POSITIVE_CONTEXT")
        r=revisions([revision(),revision("UBS")],MEM,NOW)["stocks"]["A"]
        self.assertEqual(r[0]["status"],"MULTI_BROKER_POSITIVE")
        r=revisions([revision(),revision("UBS",period="FY28")],MEM,NOW)["stocks"]["A"]
        self.assertEqual(len(r),2)
        self.assertTrue(all(x["status"]=="POSITIVE_CONTEXT" for x in r))
    def test_conflicting_and_discovery_only(self):
        r=revisions([revision(),revision(new=9),revision("UBS")],MEM,NOW)
        self.assertEqual(r["conflicting_comparisons"],1)
        self.assertEqual(r["stocks"]["A"][0]["status"],"CONFLICT")
        r=revisions([revision(verified=False),revision(kind="TARGET_REVISION"),
                     revision("NEWS"),revision(observed_at="2026-12-14T00:00:00Z")],MEM,NOW)
        self.assertFalse(r["stocks"])
    def test_guidance_polarity_and_separate_actuals(self):
        r=revision("ISSUER",kind="GUIDANCE_REVISION",metric="COST",old=12,new=10,favorable_direction="LOWER")
        out=build([filing("2026-07-01","2026-09-30",150,30,3)],[r],MEM,NOW)
        item=out["sectors"]["TECH"][0]
        self.assertEqual(item["revision_groups"][0]["status"],"POSITIVE_CONTEXT")
        self.assertEqual(item["broker_eps_context"],"UNCONFIRMED")
        self.assertFalse(out["production_certified"])
