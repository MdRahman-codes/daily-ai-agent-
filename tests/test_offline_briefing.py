"""Gemini-independent backup: deterministic and safe without live API calls."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import offline_briefing
import generate
import notify
from research_fallback import PAPERS

BDT = timezone(timedelta(hours=6))


class OfflineBriefingTests(unittest.TestCase):
    def test_backup_has_complete_three_messages_for_31_days(self):
        for day in range(31):
            when = datetime(2026, 12, 1, 7, 10, tzinfo=BDT) + timedelta(days=day)
            content=offline_briefing.create_briefing(when, history={
                "facts":[], "papers":[], "businesses":[]
            })
            self.assertEqual(content["date_key"], when.date().isoformat())
            self.assertEqual(content["content_origin"], "curated_offline_backup")
            self.assertEqual(len(content["learning"]["cybersecurity_words"]), 2)
            self.assertEqual(len(content["facts"]), 2)
            self.assertTrue(all(item.get("source_verified") is False
                                for item in content["facts"]))
            generate.validate_bangla_briefing(
                content["business_idea"], content["research_paper"], content["facts"])
            messages=notify.build_messages(content)
            self.assertEqual(len(messages), 3)
            self.assertTrue(all(len(message) < 3900 for message in messages))
            self.assertIn("RM", messages[0])
            self.assertIn("ইমিগ্রেশন", messages[0])
            self.assertIn("https://arxiv.org", messages[1])
            self.assertIn("সাইবার নিরাপত্তা", messages[1])

    def test_curated_business_ideas_exclude_odd_or_physical_service_work(self):
        import generate
        self.assertEqual(len(offline_briefing.BUSINESS_IDEAS), 31)
        for title, target, demand, plan in offline_briefing.BUSINESS_IDEAS:
            generate.validate_business_relevance({
                "title": title,
                "overview": f"{demand}। {plan}"
            })
            self.assertNotIn("সাইকেল", title)
            self.assertNotIn("মেরামত", title)

    def test_papers_all_have_noninvented_guide(self):
        ids={item[0] for item in PAPERS}
        self.assertEqual(ids, set(offline_briefing.PAPER_GUIDES))

    def test_no_live_ai_network_dependency(self):
        with patch("generate.gemini", side_effect=AssertionError("AI called")), \
             patch("generate.requests.post", side_effect=AssertionError("network called")), \
             patch("generate.requests.get", side_effect=AssertionError("network called")):
            briefing=offline_briefing.create_briefing(
                datetime(2026,12,22,7,15,tzinfo=BDT),{"papers":[],"businesses":[]})
        self.assertTrue(briefing["research_paper"]["url"].startswith("https://arxiv.org/abs/"))

    def test_31_day_idea_selection_has_distinct_titles_before_history(self):
        titles=[]
        for i in range(31):
            b=offline_briefing.create_briefing(
                datetime(2026,12,1,7,5,tzinfo=BDT)+timedelta(days=i),
                {"papers":[],"businesses":[]})
            titles.append(b["business_idea"]["title"])
        self.assertEqual(len(set(titles)),31)

    def test_backup_does_not_claim_live_verification(self):
        content=offline_briefing.create_briefing(
            datetime(2026,12,22,7,5,tzinfo=BDT),{"papers":[],"businesses":[]})
        self.assertIn("সরাসরি যাচাই করা হয়নি",content["verification_note"])
        self.assertFalse(any(item["source_verified"] for item in content["facts"]))
        self.assertIsNone(content["business_idea"]["success_probability"])


if __name__=="__main__":
    unittest.main()
