import unittest
from check_cycles import extract_cycles


class CrawlerTests(unittest.TestCase):
    def test_duplicate_tables_and_12_hour_clock(self):
        table = """<table><tr><th>Apply by</th><th>For projects starting on or after</th></tr>
        <tr><td>15 May 2026 by 11:59 PM SGT</td><td>31 Oct 2026</td></tr></table>"""
        rows = extract_cycles((table + table).encode())
        self.assertEqual(rows, [{"apply_by": "2026-05-15T23:59:00+08:00", "earliest_event_date": "2026-10-31"}])
        with self.assertRaises(ValueError):
            extract_cycles((table + table.replace("15 May", "16 May")).encode())

    def test_missing_table(self):
        with self.assertRaises(ValueError):
            extract_cycles(b"<html>Unavailable</html>")
