import sys, unittest
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from collect_uos import monday, verify_week

WEEK=date(2026,11,23)
def fixture(days=range(23,28), anchor="2026.11.25"):
    rows="".join(f"<tr><th>11/{d} ({'월화수목금토일'[d-23]})</th><td>조식</td><td>중식</td><td>석식</td></tr>" for d in days)
    return f"<html><div>{anchor}</div><table>{rows}</table></html>"

class CollectorTests(unittest.TestCase):
    def test_monday(self): self.assertEqual(monday(date(2026,11,25)),WEEK)
    def test_week(self): self.assertEqual(len(verify_week(fixture(),WEEK)),5)
    def test_weekend(self): self.assertEqual(len(verify_week(fixture(range(23,30)),WEEK)),7)
    def test_stale(self):
        with self.assertRaises(ValueError): verify_week(fixture(anchor="2025.11.25"),WEEK)
    def test_incomplete(self):
        with self.assertRaises(ValueError): verify_week(fixture(range(23,27)),WEEK)
    def test_missing_table(self):
        with self.assertRaises(ValueError): verify_week("<div>2026.11.25</div>",WEEK)
if __name__=="__main__": unittest.main()
