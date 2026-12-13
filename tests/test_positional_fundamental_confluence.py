import unittest
from scripts.nse.positional_fundamental_confluence import overlay,facts_for_cohort
DAY="2026-12-11"
NOW=DAY+"T13:40:00+00:00"

def fixture():
    s=dict(market_date=DAY,membership_key="key",membership_mode="DATED_MEMBERSHIP",
        sectors={"A":{"symbols":["S"]}},stock_ranking={"A":[dict(symbol="S",rank=1,status="RESEARCH_ELIGIBLE")]})
    o=dict(market_date=DAY,membership_key="key",options_matched=True,
        sectors={"A":[dict(symbol="S",status="ROLLOVER_OPTIONS_RESEARCH_WATCH")]})
    return s,o

def fact(**kw):
    return dict(dict(symbol="S",source="JEFFERIES",source_url="https://example.org/fact",
        kind="EPS_REVISION",rights="PUBLIC_FACTS",verified=True,metric="EPS",period="FY2027",unit="INR",
        old=10,new=12,published_at=DAY+"T10:00:00+00:00",observed_at=DAY+"T11:00:00+00:00"),**kw)

def row(s,o,r=(),l=(),now=NOW):
    return overlay(s,o,r,l,now)["sectors"]["A"][0]

class FundamentalConfluenceTests(unittest.TestCase):
    def test_positive_broker_eps_and_matched_technical(self):
        s,o=fixture()
        r=row(s,o,[fact()])
        self.assertEqual(r["status"],"MULTI_LAYER_RESEARCH_WATCH")
        self.assertEqual(r["positive_eps_brokers"],["JEFFERIES"])
        self.assertFalse(overlay(s,o,[fact()],[],NOW)["production_certified"])
    def test_target_only_and_unknown_eps_source(self):
        s,o=fixture()
        for f in (fact(kind="TARGET_REVISION"),fact(source="UNKNOWN")):
            self.assertEqual(row(s,o,[f])["status"],"UNCONFIRMED_WATCH")
    def test_conflict_across_brokers_and_equal_timestamp(self):
        s,o=fixture()
        for negative in (fact(source="UBS",new=8),fact(new=8)):
            self.assertEqual(row(s,o,[fact(),negative])["status"],"FUNDAMENTAL_CONFLICT")
    def test_no_future_private_or_other_stock(self):
        s,o=fixture()
        for f in (fact(observed_at=DAY+"T15:00:00+00:00"),fact(rights="PRIVATE"),fact(symbol="T"),fact(verified=False)):
            self.assertEqual(row(s,o,[f])["broker_eps_state"],"MISSING")
    def test_latest_revision_supersedes_prior(self):
        s,o=fixture()
        prior=fact(new=8,published_at=DAY+"T09:00:00+00:00")
        self.assertEqual(row(s,o,[prior,fact()])["broker_eps_state"],"POSITIVE")
    def test_no_technical_override_or_date_mismatch(self):
        s,o=fixture()
        s["stock_ranking"]["A"][0]["status"]="WATCH_ONLY"
        self.assertEqual(row(s,o,[fact()])["status"],"BASE_WATCH_ONLY")
        s,o=fixture()
        o["membership_key"]="other"
        self.assertEqual(row(s,o,[fact()])["status"],"UNCONFIRMED_WATCH")
        s,o=fixture()
        self.assertEqual(row(s,o,[fact()],now="2026-12-12T13:40:00+00:00")["status"],"UNCONFIRMED_WATCH")
    def test_guidance_polarity_and_disclosed_flow_not_driver(self):
        s,o=fixture()
        g=fact(kind="GUIDANCE_REVISION",metric="COST",old=10,new=8,favorable_direction="LOWER")
        self.assertEqual(row(s,o,[g])["status"],"MULTI_LAYER_RESEARCH_WATCH")
        flow=fact(kind="INSTITUTIONAL_DISCLOSED_NET_PURCHASE",event_id="A",actor="Fund A",net_value=100,
            transaction_basis="DISCLOSED_NET_BUY_MINUS_SELL")
        self.assertEqual(row(s,o,[],[flow])["status"],"UNCONFIRMED_WATCH")
