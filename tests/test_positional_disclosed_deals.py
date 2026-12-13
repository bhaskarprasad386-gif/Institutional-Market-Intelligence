import hashlib,unittest
from scripts.nse.positional_disclosed_deals import convert
from scripts.nse.positional_disclosed_participation import build

DAY="2026-12-11"; NOW=DAY+"T14:00:00+00:00"
HEADER="record_id,trade_date,symbol,client,side,quantity,price_inr\n"
PAYLOAD=(HEADER+"1,"+DAY+",S,Client A,BUY,100,10.50\n2,"+DAY+",S,Client A,SELL,30,11\n").encode()
def manifest(payload=PAYLOAD,**kw):
    return dict(dict(verified=True,complete_disclosure_scope=True,rights="PUBLIC_FACTS",
        source_sha256=hashlib.sha256(payload).hexdigest(),source_url="https://www.nseindia.com/reviewed",
        deal_type="BULK",trade_date=DAY,published_at=DAY+"T13:00:00+00:00",
        observed_at=DAY+"T13:30:00+00:00"),**kw)
def sector():
    return dict(market_date=DAY,membership_key="cohort",sectors={"A":{"symbols":["S","T"]}},
        stock_rollover={"sectors":{"A":[dict(symbol="S",status="ROLLOVER_CONFLUENCE_WATCH")]}})

class DisclosedDealsTests(unittest.TestCase):
    def test_net_not_institutional_identity(self):
        r=convert(PAYLOAD,manifest(),NOW)["records"][0]
        self.assertEqual(r["net_value"],720)
        self.assertEqual(r["disclosed_buy_value"],1050)
        self.assertEqual(r["disclosed_sell_value"],330)
        self.assertEqual(r["actor_classification"],"UNCLASSIFIED_DISCLOSED_CLIENT")
        self.assertEqual(r["kind"],"BULK_BLOCK_NET_PURCHASE")
    def test_unreviewed_and_hash_mismatch(self):
        for kw in (dict(verified=False),dict(complete_disclosure_scope=False),dict(rights="PRIVATE"),
                   dict(source_sha256="x"),dict(source_url="https://example.org/"),dict(observed_at=DAY+"T15:00:00+00:00")):
            with self.assertRaises(ValueError):convert(PAYLOAD,manifest(**kw),NOW)
    def test_duplicate_and_malformed_rows(self):
        for p in (PAYLOAD+PAYLOAD.splitlines(keepends=True)[1],
                  PAYLOAD.replace(b",SELL,",b",UNKNOWN,"),PAYLOAD.replace(b",100,",b",0.5,"),
                  PAYLOAD.replace(b",10.50",b",NaN"),PAYLOAD.replace(b"2026-12-11",b"2026-12-10")):
            with self.assertRaises(ValueError):convert(p,manifest(p),NOW)
    def test_bulk_block_separate_and_no_double_count(self):
        a=convert(PAYLOAD,manifest(),NOW)["records"][0]
        b=convert(PAYLOAD,manifest(deal_type="BLOCK"),NOW)["records"][0]
        r=build(sector(),[a,a,b],NOW)
        self.assertEqual(r["stocks"]["S"]["status"],"ROLLOVER_DISCLOSED_BUY_CONTEXT")
        self.assertEqual(r["stocks"]["S"]["layers"]["BULK_DISCLOSED_NET_VALUE"]["net_disclosed_value_inr"],720)
        self.assertEqual(r["stocks"]["S"]["layers"]["BLOCK_DISCLOSED_NET_VALUE"]["net_disclosed_value_inr"],720)
        self.assertEqual(r["stocks"]["T"]["status"],"MISSING_DISCLOSED_DEALS")
        self.assertFalse(r["production_certified"])
        self.assertNotIn("Client A",str(r))
    def test_conflict_and_future_disclosure(self):
        a=convert(PAYLOAD,manifest(),NOW)["records"][0]
        b=dict(a,net_value=800,disclosed_buy_value=1130)
        r=build(sector(),[a,b],NOW)
        self.assertEqual(r["stocks"]["S"]["status"],"DISCLOSURE_CONFLICT")
        self.assertEqual(r["conflicting_groups"],1)
        self.assertEqual(build(sector(),[dict(a,observed_at=DAY+"T15:00:00+00:00")],NOW)["stocks"]["S"]["status"],"MISSING_DISCLOSED_DEALS")
    def test_unmatched_eod_and_no_rollover_override(self):
        a=convert(PAYLOAD,manifest(),NOW)["records"][0]
        s=sector()
        s["stock_rollover"]["sectors"]["A"][0]["status"]="WATCH_ONLY"
        self.assertEqual(build(s,[a],NOW)["stocks"]["S"]["status"],"DISCLOSED_BUY_CONTEXT_ONLY")
        self.assertEqual(build(s,[a],"2026-12-12T14:00:00+00:00")["status"],"UNMATCHED_EOD_CONTEXT")
