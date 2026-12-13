import unittest
from scripts.nse.positional_earnings_extract import parse,collect
from scripts.nse.build_sector_catalysts import parse_rss

URL="https://nsearchives.nseindia.com/corporate/ixbrl/EXAMPLE_iXBRL_WEB.html"
PUB="2026-12-11T10:00:00+00:00"
NOW="2026-12-13T12:00:00+00:00"
def fixture():
    meta=[("NSE Symbol","A"),("Description of presentation currency","INR"),("Level of rounding used in financial results","Lakhs"),("Reporting Type","Quarterly")]
    fields=[("Particulars","3 months/ 6 months ended (dd-mm-yyyy)","Year to date figures for current period ended (dd-mm-yyyy)"),("A","Date of start of reporting period","01-07-2026","01-04-2026"),("B","Date of end of reporting period","30-09-2026","30-09-2026"),("D","Nature of report standalone or consolidated","Consolidated","Consolidated"),("","Revenue from operations","1,200.25","2,400"),("16","Total profit (loss) for period","(50.00)","20"),("","Basic earnings (loss) per share from continuing and discontinued operations","-2.50","1")]
    def table(rows):
        return "<table>"+"".join("<tr>"+"".join("<td>"+c+"</td>" for c in row)+"</tr>" for row in rows)+"</table>"
    return (table(meta)+table(fields)).encode()
class EarningsExtractTests(unittest.TestCase):
    def test_quarter_not_ytd_and_scale(self):
        r=parse(fixture(),"A",URL,PUB,NOW)
        self.assertEqual(r["revenue_inr"],120025000)
        self.assertEqual(r["profit_inr"],-5000000)
        self.assertEqual(r["eps_inr"],-2.5)
        self.assertEqual(r["basis"],"consolidated")
        self.assertNotIn("direction",r)
    def test_identity_currency_period_and_url(self):
        for raw,symbol,url in [(fixture(),"B",URL),(fixture().replace(b"INR",b"USD"),"A",URL),(fixture().replace(b"01-07-2026",b"01-04-2026"),"A",URL),(fixture(),"A","https://other.example/filing")]:
            with self.assertRaises(ValueError):parse(raw,symbol,url,PUB,NOW)
    def test_duplicate_and_bounded_discovery(self):
        r=dict(source="NSE_FINANCIALS",source_url=URL,symbol="A",published_at=PUB,observed_at=NOW)
        out=collect([r,r],lambda _:fixture())
        self.assertEqual(out["attempted"],1)
        self.assertEqual(out["extracted"],1)
        self.assertEqual(collect([r],lambda _:b"unrecognized")["extracted"],0)
    def test_explicit_symbol_and_diagnostics(self):
        raw=b'<rss><channel><item><title>ABC: Financial Results</title><link>https://nsearchives.nseindia.com/filing</link><pubDate>Fri, 11 Dec 2026 10:00:00 GMT</pubDate></item><item><title>Unknown</title><link>https://nsearchives.nseindia.com/other</link><pubDate>Fri, 11 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        d={}
        rows=parse_rss(raw,"NSE_FINANCIALS",{"example limited":"ABC"},NOW,d)
        self.assertEqual([r["symbol"] for r in rows],["ABC"])
        self.assertEqual(d["items"],2)
        self.assertEqual(d["unmapped_or_ambiguous"],1)

    def test_missing_or_ambiguous_header_rejected(self):
        for raw in (fixture().replace(b"Particulars",b"Unknown"),fixture().replace(b"Year to date figures for current period ended (dd-mm-yyyy)",b"3 months/ 6 months ended (dd-mm-yyyy)")):
            with self.assertRaises(ValueError):parse(raw,"A",URL,PUB,NOW)
    def test_reordered_explicit_columns(self):
        raw=fixture()
        import re
        def reverse(match):
            cells=re.findall(b"<td>.*?</td>",match[0])
            if len(cells)>=3:cells[-2:]=cells[-2:][::-1]
            return b"<tr>"+b"".join(cells)+b"</tr>"
        raw=re.sub(b"<tr>.*?</tr>",reverse,raw)
        r=parse(raw,"A",URL,PUB,NOW)
        self.assertEqual(r["revenue_inr"],120025000)
        self.assertEqual(r["period_column"],"EXPLICIT_QUARTER")
        self.assertEqual(len(r["source_sha256"]),64)
    def test_missing_quarter_does_not_fall_back_to_ytd(self):
        with self.assertRaises(ValueError):parse(fixture().replace(b"1,200.25",b""),"A",URL,PUB,NOW)
    def test_unsupported_discovery_link_counts(self):
        r=dict(source="NSE_FINANCIALS",source_url="https://nsearchives.nseindia.com/corporate/sample.pdf",symbol="A",published_at=PUB,observed_at=NOW)
        out=collect([r],lambda _:self.fail("PDF must not be fetched by HTML parser"))
        self.assertEqual(out["unsupported_link_types"],{"pdf":1})
        self.assertEqual(out["attempted"],0)
