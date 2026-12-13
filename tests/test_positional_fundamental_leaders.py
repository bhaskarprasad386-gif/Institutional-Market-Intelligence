import unittest
from scripts.nse.positional_fundamental_leaders import summarize_leading,revision_momentum
from scripts.nse.positional_sector_leadlag import report
from scripts.nse.positional_catalysts import direction

NOW="2026-12-13T12:00:00+00:00"
MEM={"A":"IT","B":"IT","C":"IT"}
def growth(symbol="A",event_id="a",old=5,new=10,**kw):
    x=dict(kind="EARNINGS_GROWTH",symbol=symbol,event_id=event_id,
        old=old,new=new,unit="PCT",comparison_basis="YOY_GROWTH_RATE",
        source="PUBLIC FILING",source_url="https://example.org/fact",
        published_at="2026-12-11T10:00:00+00:00",observed_at="2026-12-11T11:00:00+00:00",
        metric="EPS_GROWTH",period="Q2FY27",rights="PUBLIC_FACTS",verified=True)
    x.update(kw)
    return x

class FundamentalLeaderTests(unittest.TestCase):
    def test_distinct_stock_breadth_and_duplicate_disclosures(self):
        a=growth()
        x=summarize_leading([a,dict(a,source="OTHER"),growth("B","b")],MEM,NOW)
        self.assertEqual(x["sectors"]["IT"]["layers"]["EARNINGS_GROWTH"]["positive_stocks"],2)
    def test_conflict_rejected(self):
        a=growth()
        x=summarize_leading([a,dict(a,new=-5)],MEM,NOW)
        self.assertEqual(x["conflicting_disclosures"],1)
        self.assertEqual(x["sectors"],{})
    def test_future_and_invalid_comparison(self):
        x=summarize_leading([growth(observed_at="2026-12-14T11:00:00+00:00"),growth(comparison_basis="QOQ")],MEM,NOW)
        self.assertEqual(x["sectors"],{})
        self.assertEqual(x["rejected"],1)
    def test_disclosed_flow_requires_signed_net(self):
        a=growth(kind="PROMOTER_NET_PURCHASE",net_value=500,unit="INR",actor="PROMOTER",transaction_basis="DISCLOSED_NET_BUY_MINUS_SELL")
        x=summarize_leading([a],MEM,NOW)
        self.assertEqual(x["sectors"]["IT"]["layers"]["PROMOTER_NET_PURCHASE"]["positive_stocks"],1)
        self.assertEqual(summarize_leading([dict(a,transaction_basis="VOLUME")],MEM,NOW)["sectors"],{})
    def test_revision_momentum_requires_two_windows(self):
        a=growth(kind="EPS_REVISION",metric="EPS",unit="INR")
        b=dict(a,symbol="B",event_id="b")
        x=revision_momentum([a,b],MEM,NOW)
        self.assertIsNone(x["IT"]["acceleration"])
        earlier=[dict(r,old=10,new=5,published_at="2026-11-25T10:00:00+00:00",observed_at="2026-11-25T11:00:00+00:00") for r in (a,b)]
        self.assertEqual(revision_momentum([a,b]+earlier,MEM,NOW)["IT"]["acceleration"],2)
    def test_leadlag_does_not_select_from_holdout(self):
        def rows(reverse=False):
            out=[]
            for i in range(4):
                trigger=i%2==0
                effect=3 if trigger != reverse else -2
                out.extend([dict(session=i*17,sector="A",relative5=1 if trigger else -1,acceleration=1,relative10=0,relative15=0),
                            dict(session=i*17,sector="B",relative5=0,acceleration=0,relative10=effect,relative15=effect)])
            return out
        x=report({"development":rows(),"validation":rows(True),"holdout":rows(True)},min_events=2)
        self.assertEqual(len(x["relationships"]),1)
        self.assertEqual(x["relationships"][0]["leader"],"A")
        self.assertLess(x["relationships"][0]["holdout"]["effect15_pp"],0)
        self.assertFalse(x["production_certified"])
    def test_no_history(self):
        self.assertEqual(report({})["status"],"INSUFFICIENT_HISTORY")

    def test_lower_credit_cost_guidance_is_favorable(self):
        a=growth(kind="GUIDANCE_REVISION",old=2,new=1.5,metric="CREDIT_COST",favorable_direction="LOWER")
        self.assertEqual(direction(a),.5)
        a.pop("favorable_direction")
        with self.assertRaises(ValueError):
            direction(a)
