import unittest
from scripts.nse.positional_institutional_ownership import ownership,signed_transactions,build
NOW="2026-12-11T14:00:00Z"
MEM={"A":"TECH"}
def holding(period="2026-09-30",held=150,**changes):
    r=dict(symbol="A",isin="INE123456789",holder_class="FPI",category_definition="FPI_AGGREGATE",
           scope="ISSUER_AGGREGATE_EQUITY",period_end=period,held_shares=held,total_shares=1000,
           source_url="https://www.nseindia.com/disclosures",source_sha256="a"*64,
           published_at="2026-10-20T08:00:00Z",observed_at="2026-11-01T08:00:00Z",
           verified=True,rights="PUBLIC_FACTS",complete_category_scope=True)
    r.update(changes);return r
def txn(**changes):
    r=dict(symbol="A",kind="PROMOTER_NET_PURCHASE",actor="reviewed actor",actor_classification="PROMOTER",
        source="NSE",source_url="https://www.nseindia.com/disclosures",source_sha256="b"*64,
        published_at="2026-12-10T10:00:00Z",observed_at="2026-12-10T12:00:00Z",event_id="1",
        metric="DISCLOSED_NET",period="2026-12-10",unit="INR",verified=True,rights="PUBLIC_FACTS",
        transaction_basis="DISCLOSED_NET_BUY_MINUS_SELL",complete_disclosure_scope=True,
        disclosed_buy_value=120,disclosed_sell_value=20,net_value=100)
    r.update(changes);return r
def sector(eligible=True):
    return dict(market_date="2026-12-11",membership_key="key",
        sectors={"TECH":{"symbols":["A"]}},
        stock_ranking={"TECH":[dict(symbol="A",status="RESEARCH_ELIGIBLE" if eligible else "WATCH_ONLY")]},
        stock_rollover={"sectors":{"TECH":[dict(symbol="A",status="ROLLOVER_CONFLUENCE_WATCH")]}})
class InstitutionalOwnershipTests(unittest.TestCase):
    def test_comparable_quarter_and_no_class_summing(self):
        rows=[holding(),holding("2026-06-30",100)]
        rows += [dict(r,holder_class="MUTUAL_FUND",category_definition="MF") for r in rows]
        o=ownership(rows,MEM,NOW)["stocks"]["A"]
        self.assertEqual(set(o),{"FPI","MUTUAL_FUND"})
        self.assertAlmostEqual(o["FPI"]["ownership_change_pp"],5)
        self.assertEqual(o["FPI"]["status"],"OWNERSHIP_INCREASE_CONTEXT")
    def test_capital_base_and_identity_changed(self):
        a=ownership([holding(total_shares=2000),holding("2026-06-30",100)],MEM,NOW)
        self.assertEqual(a["stocks"]["A"]["FPI"]["status"],"CAPITAL_BASE_CHANGED")
        a=ownership([holding(category_definition="NEW"),holding("2026-06-30",100)],MEM,NOW)
        self.assertEqual(a["stocks"]["A"]["FPI"]["status"],"IDENTITY_OR_DEFINITION_CHANGED")
    def test_missing_future_and_conflicting_quarter(self):
        a=ownership([holding(),holding("2026-03-31",100)],MEM,NOW)
        self.assertEqual(a["stocks"]["A"]["FPI"]["status"],"MISSING_COMPARABLE_QUARTER")
        a=ownership([holding(observed_at="2026-12-12T00:00:00Z")],MEM,NOW)
        self.assertEqual(a["rejected"],1)
        a=ownership([holding(),holding(held=160)],MEM,NOW)
        self.assertEqual(a["stocks"]["A"]["FPI"]["status"],"CONFLICT")
    def test_transaction_dedup_reconciliation_and_identity(self):
        a=signed_transactions([txn(),txn(event_id="copy")],MEM,NOW)
        self.assertEqual(a["stocks"]["A"]["PROMOTER"]["observations"],1)
        a=signed_transactions([txn(net_value=99),txn(actor_classification="UNCLASSIFIED")],MEM,NOW)
        self.assertEqual(a["rejected"],2)
        self.assertFalse(a["stocks"])
    def test_transaction_conflict_not_positive(self):
        a=signed_transactions([txn(),txn(disclosed_buy_value=140,net_value=120)],MEM,NOW)
        self.assertEqual(a["stocks"]["A"]["PROMOTER"]["status"],"CONFLICT")
    def test_rollover_context_never_promotes_base_ineligible(self):
        rows=[holding(),holding("2026-06-30",100)]
        a=build(sector(),rows,[],[],NOW)["stocks"]["A"]
        self.assertEqual(a["status"],"OWNERSHIP_ROLLOVER_RESEARCH_CONTEXT")
        a=build(sector(False),rows,[],[],NOW)["stocks"]["A"]
        self.assertEqual(a["status"],"OWNERSHIP_CONTEXT_ONLY")
        a=build(sector(),rows,[txn(disclosed_buy_value=20,disclosed_sell_value=120,net_value=-100)],[],NOW)["stocks"]["A"]
        self.assertEqual(a["status"],"CONFLICT_CONTEXT")
    def test_unmatched_date_and_missing_evidence(self):
        a=build(sector(),[],[],[],NOW)
        self.assertEqual(a["stocks"]["A"]["status"],"MISSING_DISCLOSURES")
        self.assertFalse(a["production_certified"])
        a=build(sector(),[],[],[],"2026-12-12T14:00:00Z")
        self.assertEqual(a["status"],"UNMATCHED_EOD_CONTEXT")
