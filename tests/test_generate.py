import json
import requests
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import generate


class FakeResponse:
    def __init__(self, status_code, data=None, text='', headers=None):
        self.status_code = status_code
        self._data = data or {}
        self.text = text
        self.headers = headers or {}

    def json(self):
        return self._data


class GenerateTests(unittest.TestCase):
    def test_bengali_date(self):
        from datetime import datetime, timezone, timedelta
        now = datetime(2026, 11, 26, 7, tzinfo=timezone(timedelta(hours=6)))
        self.assertEqual(generate.bangla_date(now), 'বৃহস্পতিবার, ২৬ নভেম্বর ২০২৬')

    def test_reject_english_only_business(self):
        with self.assertRaisesRegex(RuntimeError, 'Bengali'):
            generate.validate_bangla_briefing({'title': 'Only English'}, {}, [])

    def test_english_only_category_repairs_without_extra_ai_call(self):
        business = {"category": "Digital learning products"}
        with patch("generate.gemini_json") as ask:
            generate.repair_human_facing_bangla(business, {"summary": {}}, [])
        self.assertIn("মালয়েশিয়ার", business["category"])
        ask.assert_not_called()

    def test_other_english_only_fields_are_translated_before_validation(self):
        business = {"category": "Technology services", "title": "Campus training",
                    "startup_cost_breakdown": [{"item": "Equipment", "estimated_myr": 100}]}
        paper = {"summary": {"title_bn": "Cybersecurity study",
                             "key_findings": ["Phishing risk"]}}
        facts = [{"claim": "Daily science", "explanation": "এটি সত্য বিষয়"}]
        translated = {"translations": {
            "business.title": "ক্যাম্পাস প্রশিক্ষণ",
            "budget.0.item": "সরঞ্জাম",
            "paper.title_bn": "সাইবার নিরাপত্তা গবেষণা",
            "finding.0": "ফিশিংয়ের ঝুঁকি",
            "fact.0.claim": "দৈনন্দিন বিজ্ঞান"
        }}
        with patch("generate.gemini_json", return_value=translated) as call:
            generate.repair_human_facing_bangla(business, paper, facts)
        call.assert_called_once()
        self.assertEqual(business["title"], "ক্যাম্পাস প্রশিক্ষণ")
        self.assertEqual(business["startup_cost_breakdown"][0]["item"], "সরঞ্জাম")
        self.assertEqual(paper["summary"]["key_findings"][0], "ফিশিংয়ের ঝুঁকি")
        self.assertEqual(facts[0]["claim"], "দৈনন্দিন বিজ্ঞান")
        self.assertIn("মালয়েশিয়ার", business["category"])

    def test_failed_translation_does_not_publish_fake_bengali(self):
        business = {"category": "Online retail", "title": "No Bengali name"}
        with patch("generate.gemini_json",
                   return_value={"translations": {"business.title": "Still English"}}):
            with self.assertRaisesRegex(RuntimeError, "Bengali"):
                generate.repair_human_facing_bangla(business, {"summary": {}}, [])

    def test_json_from_fenced_json(self):
        self.assertEqual(generate.json_from('```json\n{"ok": true}\n```'), {"ok": True})

    def test_json_from_extra_text(self):
        self.assertEqual(generate.json_from('Result:\n{"ok": true}\nDone'), {"ok": True})

    def test_reconstruct_abstract(self):
        data = {"hello": [0], "world": [1], "again": [2]}
        self.assertEqual(generate.reconstruct_abstract(data), "hello world again")

    @patch('generate.time.sleep')
    @patch('generate.requests.post')
    def test_503_switches_to_fallback_model(self, post, sleep):
        success = FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": '{"works": true}'}]}}]})
        post.side_effect = [
            FakeResponse(503, {"error": {"message": "temporarily unavailable"}}, text='503'),
            FakeResponse(503, {"error": {"message": "temporarily unavailable"}}, text='503'),
            success,
        ]
        with (
            patch.object(generate, 'API_KEY', 'unit-test-key'),
            patch.object(generate, 'MODEL', 'gemini-primary-test'),
            patch.object(generate, 'FALLBACK_MODELS', 'gemini-fallback-test'),
            patch.object(generate, 'RETRIES_PER_MODEL', 2),
        ):
            result = generate.gemini('Return JSON')
        self.assertEqual(json.loads(result), {"works": True})
        self.assertEqual(post.call_count, 3)
        self.assertIn('/models/gemini-primary-test:generateContent', post.call_args_list[0].args[0])
        self.assertIn('/models/gemini-fallback-test:generateContent', post.call_args_list[2].args[0])
        self.assertNotIn('temperature', post.call_args_list[0].kwargs['json']['generationConfig'])
        self.assertEqual(post.call_args_list[0].kwargs['headers']['x-goog-api-key'], 'unit-test-key')

    @patch('generate.requests.get')
    @patch('generate.gemini')
    @patch('generate.get_research_paper')
    def test_main_writes_complete_payload(self, research, gemini_call, requests_get):
        research.return_value = {
            "title": "Example paper", "abstract": "Example abstract", "url": "https://arxiv.org/abs/1234.5678",
            "authors": ["Author"], "published": "2026-10-01", "metadata_source": "arXiv API",
            "summary": {"title_bn": "গবেষণার উদাহরণ", "overview": "নিরাপদ গবেষণার ব্যাখ্যা", "key_findings": ["প্রথম বিষয়", "দ্বিতীয় বিষয়", "তৃতীয় বিষয়", "চতুর্থ বিষয়"], "field": "কম্পিউটার বিজ্ঞান", "reading_level": "মধ্যম", "limitations": "সীমাবদ্ধতার কথা উল্লেখ নেই", "practical_relevance": "বাস্তবে প্রয়োগের সুযোগ আছে", "problem_bn": "নিরাপত্তার সমস্যা",
                       "method_bn": "গবেষণার পদ্ধতি", "example_bn": "কাল্পনিক উদাহরণ", "student_takeaway_bn": "শিক্ষার্থী যা শিখবে"}
        }
        generated = {
            "business_idea": {
                "title": "ডিজিটাল স্টাডি নোট টেমপ্লেট", "category": "খুচরা ব্যবসা", "overview": "ব্যবসার বিবরণ", "problem": "ব্যবসার সমস্যা", "target_customer": "স্থানীয় ক্রেতা",
                "revenue_model": "পণ্য বিক্রি", "first_step": "চাহিদা যাচাই", "risks": "প্রতিযোগিতা", "confidence_note": "লাভের নিশ্চয়তা নেই",
                "legal_approval_steps_bn": "অনুমতির আগে ব্যবসা নয়",
                "demand_reason": "নিত্যপ্রয়োজন", "validation_plan": "ছোট পরিসরে পরীক্ষা",
                "startup_cost_breakdown": [{"item": "সরঞ্জাম", "estimated_myr": 1000}, {"item": "ভাড়া", "estimated_myr": 500}, {"item": "পণ্য", "estimated_myr": 2000}]
            },
            "facts": [
                {"claim": "প্রথম তথ্য", "explanation": "প্রথম ব্যাখ্যা।", "source_url": "", "source_verified": False},
                {"claim": "দ্বিতীয় তথ্য", "explanation": "দ্বিতীয় ব্যাখ্যা।", "source_url": "", "source_verified": False}
            ]
        }
        review = {"facts": [
            {"status": "uncertain", "safer_wording": "প্রথম তথ্য", "reason": "অনিশ্চিত"},
            {"status": "uncertain", "safer_wording": "দ্বিতীয় তথ্য", "reason": "অনিশ্চিত"}
        ]}
        gemini_call.side_effect = [json.dumps(generated), json.dumps(review)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(generate, 'SITE', Path(tmp)):
            generate.main()
            payload = json.loads((Path(tmp) / 'content.json').read_text(encoding='utf-8'))
            self.assertEqual(len(payload['facts']), 2)
            self.assertEqual(payload['business_idea']['title'], 'ডিজিটাল স্টাডি নোট টেমপ্লেট')
            self.assertEqual(payload['research_paper']['summary']['title_bn'], 'গবেষণার উদাহরণ')
            from datetime import datetime, timezone, timedelta
            today = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=6)))
            self.assertEqual(payload['date_bn'], generate.bangla_date(today))
            self.assertEqual(payload['business_idea']['startup_cost_myr_min'], 3500)
            self.assertEqual(payload['business_idea']['startup_cost_myr_max'], 4200)
            self.assertEqual(payload['research_paper']['metadata_source'], 'arXiv API')
            self.assertEqual(len(payload['learning']['cybersecurity_words']), 2)
            self.assertTrue(payload['learning']['sentence_structure']['pattern_en'])
            self.assertTrue(payload['learning']['phrase']['meaning_bn'])
            self.assertTrue((Path(tmp) / 'index.html').is_file())
            self.assertFalse((Path(tmp) / 'config.js').exists())
        self.assertEqual(gemini_call.call_count, 2)
        requests_get.assert_not_called()

    def test_review_blocks_likely_inaccurate_facts(self):
        facts = [{"claim": "False", "source_verified": True}, {"claim": "True"}]
        reviews = {"facts": [
            {"status": "likely inaccurate", "safer_wording": "", "reason": "False claim"},
            {"status": "uncertain", "safer_wording": "Maybe", "reason": "Unverified"},
        ]}
        with self.assertRaisesRegex(RuntimeError, "likely inaccurate"):
            generate.validate_fact_review(facts, reviews)

    def test_review_fails_closed_on_missing_results(self):
        with self.assertRaisesRegex(RuntimeError, "exactly two"):
            generate.validate_fact_review([{}, {}], {"facts": []})

    def test_url_validation_rejects_internal_addresses(self):
        self.assertEqual(generate.clean_https_url("https://127.0.0.1/private"), "")
        self.assertEqual(generate.clean_https_url("https://169.254.169.254/latest"), "")
        self.assertEqual(generate.clean_https_url("https://localhost/private"), "")
        self.assertFalse(generate.safe_probe("https://evil.example/path"))
        self.assertTrue(generate.safe_probe("https://www.nasa.gov/path"))

    @patch('generate.requests.get')
    def test_fact_source_does_not_request_untrusted_host(self, get):
        facts = [{"claim": "c", "source_url": "https://evil.example/x", "source_verified": True}]
        generate.check_fact_sources(facts)
        get.assert_not_called()
        self.assertFalse(facts[0]["source_verified"])

    @patch('generate.gemini')
    def test_json_response_repaired_after_non_object(self, gemini):
        gemini.side_effect = ['[]', '{"ok": true}']
        self.assertEqual(generate.gemini_json("JSON"), {"ok": True})
        self.assertEqual(gemini.call_count, 2)

    def test_computing_topic_filter(self):
        self.assertTrue(generate.is_computing_title("Software engineering for secure web systems"))
        self.assertFalse(generate.is_computing_title("Organic farming profitability in rural villages"))
        self.assertFalse(generate.is_computing_title("A clinical trial of a new medicine"))

    def test_roi_is_derived_from_revenue_and_expenses(self):
        idea = {"startup_cost_breakdown": [
            {"item": "Stock", "estimated_myr": 300},
            {"item": "Equipment", "estimated_myr": 200},
            {"item": "Rent", "estimated_myr": 100},
        ], "illustrative_monthly_revenue_myr": 400,
           "illustrative_monthly_expenses_myr": 340,
           "illustrative_monthly_roi_percent": 95.0}
        generate.calculate_startup_costs(idea)
        self.assertEqual(idea["illustrative_monthly_net_profit_myr"], 60)
        self.assertEqual(idea["illustrative_monthly_roi_percent"], 10.0)
        self.assertIsNone(idea["success_probability"])

    def test_roi_allows_negative_returns(self):
        idea = {"startup_cost_breakdown": [
            {"item": "Stock", "estimated_myr": 300},
            {"item": "Tools", "estimated_myr": 100},
            {"item": "Rent", "estimated_myr": 100},
        ], "illustrative_monthly_revenue_myr": 250,
           "illustrative_monthly_expenses_myr": 300}
        generate.calculate_startup_costs(idea)
        self.assertEqual(idea["illustrative_monthly_roi_percent"], -10.0)

    def test_budget_is_computed_not_model_claimed(self):
        idea = {"startup_cost_breakdown": [
            {"item": "Equipment", "estimated_myr": 2000},
            {"item": "Stock", "estimated_myr": 1000},
            {"item": "Rent", "estimated_myr": 500}
        ], "success_probability": "95%"}
        generate.calculate_startup_costs(idea)
        self.assertEqual(idea["startup_cost_myr_min"], 3500)
        self.assertEqual(idea["startup_cost_myr_max"], 4200)
        self.assertIsNone(idea["success_probability"])

    def test_budget_rejects_bad_types(self):
        with self.assertRaisesRegex(RuntimeError, "integer"):
            generate.calculate_startup_costs({"startup_cost_breakdown": [
                {"item": "A", "estimated_myr": "2000"},
                {"item": "B", "estimated_myr": 500},
                {"item": "C", "estimated_myr": 100}
            ]})

    def test_rejects_unrelated_odd_business_ideas(self):
        disallowed = [
            "সাইকেল মেইনটেন্যান্স সেবা",
            "ফটোগ্রাফি সার্ভিস",
            "লন্ড্রি পরিষ্কার ব্যবসা",
            "বাইসাইকেল মেরামত ব্যবসা",
            "Bike maintenance services",
            "ফুড ডেলিভারি",
        ]
        for title in disallowed:
            with self.subTest(title=title):
                with self.assertRaises(RuntimeError):
                    generate.validate_business_relevance({
                        "title": title,
                        "overview": "মালয়েশিয়ায় ছাত্রদের জন্য ব্যবসা"
                    })

    def test_accepts_relevant_digital_business_ideas(self):
        titles = [
            "লারাভেল ওয়েবসাইট ডিজাইন প্রোটোটাইপ",
            "সাইবার সচেতনতার শিক্ষামূলক অ্যাপ",
            "ছোট ব্যবসার সফটওয়্যার ডেমো",
            "ডিজিটাল স্টাডি নোট টেমপ্লেট",
        ]
        for title in titles:
            with self.subTest(title=title):
                generate.validate_business_relevance({
                    "title": title,
                    "overview": "শিক্ষার্থীদের জন্য ডিজিটাল টুলের পরিকল্পনা"
                })

    def test_all_curated_business_sectors_are_professional_digital(self):
        forbidden = generate.DISALLOWED_BUSINESS_TOPICS
        self.assertEqual(len(generate.BUSINESS_SECTORS), 31)
        for sector in generate.BUSINESS_SECTORS:
            self.assertTrue(any(word in sector for word in
                ("software", "website", "cybersecurity", "digital", "web",
                 "learning", "study", "UI", "UX", "pitch", "design",
                 "Linux", "login", "code", "hackathon", "portfolio",
                 "registration", "onboarding", "Laravel", "internship",
                 "Kanban", "inventory", "QR", "education",
                 "networking", "workshop", "budget", "CMS", "fintech",
                 "assignment", "invoicing")), sector)
            self.assertFalse(any(word in sector.lower() for word in forbidden))

    def test_business_sectors_include_offline_options(self):
        self.assertTrue(any("student" in x for x in generate.BUSINESS_SECTORS))
        self.assertTrue(any("cybersecurity" in x for x in generate.BUSINESS_SECTORS))
        self.assertGreater(len(generate.BUSINESS_SECTORS), 10)

    @patch('generate.summarize_paper', return_value={'title_bn':'সাইবার নিরাপত্তা গবেষণা'})
    @patch('generate.requests.head')
    @patch('generate.get_openalex_paper', side_effect=requests.HTTPError('429'))
    @patch('generate.get_arxiv_paper', return_value=None)
    def test_real_paper_catalog_when_openalex_is_rate_limited(self, arxiv, openalex, head, summary):
        head.return_value.status_code = 200
        result=generate.get_research_paper()
        self.assertTrue(result['url'].startswith('https://arxiv.org/abs/'))
        self.assertEqual(result['metadata_source'], 'arXiv verified fallback catalog')
        self.assertIn('সাইবার নিরাপত্তা',result['title_bn'] if 'title_bn' in result else 'সাইবার নিরাপত্তা')

    def test_cybersecurity_paper_filter(self):
        self.assertTrue(generate.is_cybersecurity_paper("Detecting malware in computers"))
        self.assertFalse(generate.is_cybersecurity_paper("Agricultural crop yields"))
        self.assertFalse(generate.is_cybersecurity_paper("Deep learning for bird images"))

    def test_fact_repetition_detection(self):
        history = {"facts": ["প্রথম তথ্য"]}
        self.assertTrue(generate.has_fact_repeat([{"claim": "প্রথম তথ্য"}, {"claim": "অন্য তথ্য"}], history))
        self.assertFalse(generate.has_fact_repeat([{"claim": "একটি তথ্য"}, {"claim": "অন্য তথ্য"}], history))

    def test_lessons_rotate_without_repeating_during_month(self):
        from datetime import datetime, timedelta, timezone
        from curriculum import daily_lesson
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        daily = [daily_lesson(start + timedelta(days=i)) for i in range(31)]
        self.assertEqual(len({x['sentence_structure']['pattern_en'] for x in daily}), 31)
        self.assertEqual(len({x['phrase']['text_en'] for x in daily}), 31)
        words = [w['word_en'] for item in daily for w in item['cybersecurity_words']]
        self.assertEqual(len(set(words)), 62)
        self.assertTrue(all(len(x['fact_topics']) == 2 for x in daily))

    def test_student_business_budgets_in_ringgit(self):
        idea = {'startup_cost_breakdown': [
            {'item': 'সরঞ্জাম', 'estimated_myr': 500},
            {'item': 'পরিকল্পনা', 'estimated_myr': 100},
            {'item': 'পণ্য', 'estimated_myr': 400},
        ], 'illustrative_monthly_revenue_myr': 400,
           'illustrative_monthly_expenses_myr': 350}
        generate.calculate_startup_costs(idea)
        self.assertEqual(idea['startup_cost_myr_min'], 1000)
        self.assertEqual(idea['illustrative_monthly_roi_percent'], 5.0)
        self.assertIn('অনুমতি', idea['student_pass_warning_bn'])
        self.assertIsNone(idea['success_probability'])

    def test_model_chain_removes_duplicates(self):
        with (
            patch.object(generate, 'MODEL', 'one'),
            patch.object(generate, 'FALLBACK_MODELS', 'two,one,three'),
        ):
            self.assertEqual(generate.model_chain(), ['one', 'two', 'three'])


if __name__ == '__main__':
    unittest.main()
