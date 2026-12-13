import unittest
from scripts.nse.positional_calendar_integrity import compare,validate
def fixture():
    return dict(verified=True,complete_session_scope=True,segment="NSE_EQUITY_FO",
        **{"from":"2026-01-01","to":"2026-01-05"},
        sessions=["2026-01-01","2026-01-02","2026-01-05"],
        source_url="https://www.nseindia.com/reviewed",source_sha256="a"*64,
        reviewed_at="2026-01-06T12:00:00Z")
class CalendarTests(unittest.TestCase):
    def test_exact_missing_and_unexpected(self):
        r=compare(fixture(),["2026-01-01","2026-01-03","2026-01-05","2026-01-06"])
        self.assertEqual(r["status"],"CONTINUITY_GAPS")
        self.assertEqual(r["missing_sessions"],["2026-01-02"])
        self.assertEqual(r["unexpected_sessions"],["2026-01-03"])
        self.assertEqual(r["outside_reviewed_range"],1)
    def test_matched_reviewed_sessions_not_weekday_inference(self):
        m=fixture();m["sessions"].insert(2,"2026-01-03")
        self.assertEqual(compare(m,m["sessions"])["status"],"CONTINUITY_MATCHED")
    def test_invalid_review_and_duplicate(self):
        for changes in ({"verified":False},{"complete_session_scope":False},
            {"source_url":"https://example.com/data"},{"sessions":["2026-01-01","2026-01-01"]}):
            with self.assertRaises(ValueError):validate(dict(fixture(),**changes))
        with self.assertRaises(ValueError):compare(fixture(),["2026-01-01","2026-01-01"])
