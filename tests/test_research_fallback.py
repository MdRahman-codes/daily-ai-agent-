import unittest
from datetime import datetime, timezone
from research_fallback import PAPERS, choose_paper


class CatalogTests(unittest.TestCase):
    def test_paper_metadata_has_real_arxiv_ids(self):
        self.assertGreaterEqual(len(PAPERS), 10)
        self.assertTrue(all(len(x)==4 and x[0][:2].isdigit() for x in PAPERS))

    def test_history_avoids_previous_paper(self):
        date=datetime(2026,12,1,tzinfo=timezone.utc)
        first=choose_paper({"papers":[]},date)
        next_paper=choose_paper({"papers":[first["url"]]},date)
        self.assertNotEqual(first["url"],next_paper["url"])
        self.assertTrue(next_paper["url"].startswith("https://arxiv.org/abs/"))


if __name__=="__main__":
    unittest.main()
