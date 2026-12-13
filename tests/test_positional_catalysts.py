import unittest
from scripts.nse.positional_catalysts import summarize,validate
from scripts.nse.build_sector_catalysts import parse_rss

NOW="2026-12-13T12:00:00+00:00"
def fact(symbol="A",source="JEFFERIES",old=10,new=12,**kw):
    x=dict(symbol=symbol,source=source,source_url="https://example.org/fact",kind="EPS_REVISION",
           published_at="2026-12-11T10:00:00+00:00",observed_at="2026-12-11T11:00:00+00:00",
           metric="EPS",period="FY27",unit="INR",old=old,new=new,rights="PUBLIC_FACTS",verified=True)
    x.update(kw)
    return x

class CatalystTests(unittest.TestCase):
    def test_breadth_counts_stocks_not_reports(self):
        rows=[fact(),fact(source="UBS"),fact("B")]
        x=summarize(rows,{"A":"IT","B":"IT","C":"IT"},NOW)["sectors"]["IT"]
        self.assertEqual(x["positive_stocks"],2)
        self.assertEqual(x["event_count"],3)
        self.assertEqual(x["status"],"POSITIVE_REVISION_WATCH")
        self.assertEqual(x["mapped_stocks"],3)
    def test_revision_dedup_and_conflict(self):
        x=summarize([fact(),fact(new=8,published_at="2026-12-12T10:00:00+00:00",observed_at="2026-12-12T11:00:00+00:00"),fact(source="UBS")],{"A":"IT"},NOW)["sectors"]["IT"]
        self.assertEqual(x["event_count"],2)
        self.assertEqual(x["mixed_stocks"],1)
    def test_future_observation_excluded(self):
        self.assertEqual(summarize([fact(observed_at="2026-12-14T11:00:00+00:00")],{"A":"IT"},NOW)["sectors"],{})
    def test_unverified_and_private_not_published(self):
        x=summarize([fact(verified=False),fact(rights="PRIVATE"),fact(source_url="http://example.org")],{"A":"IT"},NOW)
        self.assertEqual(x["rejected"],3)
        self.assertEqual(x["sectors"],{})
    def test_negative_eps_change_works(self):
        x=summarize([fact(old=-5,new=-2)],{"A":"IT"},NOW)["sectors"]["IT"]
        self.assertEqual(x["positive_stocks"],1)
    def test_rss_discovery_never_directional(self):
        raw=b'<rss><channel><item><title>Example Limited - Financial Results</title><link>https://nsearchives.nseindia.com/filing</link><pubDate>Fri, 11 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        rows=parse_rss(raw,"NSE_FINANCIALS",{"example limited":"A"},NOW)
        self.assertEqual(rows[0]["kind"],"DISCOVERY_ONLY")
        self.assertEqual(summarize(rows,{"A":"IT"},NOW)["sectors"],{})
    def test_xml_entity_rejected(self):
        with self.assertRaises(ValueError):
            parse_rss(b'<!DOCTYPE rss><rss/>',"NSE",{},NOW)
