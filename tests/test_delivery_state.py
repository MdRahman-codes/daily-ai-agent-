"""Regression tests: partial sends, confirmed IDs, conservative ambiguity and conflicts."""
import base64
import copy
import json
import unittest
from unittest.mock import patch

import delivery_state
import notify


DAY = "2026-12-01"


class Response:
    def __init__(self, code, data=None):
        self.status_code = code
        self.ok = code < 400
        self._data = data or {}

    def json(self):
        return self._data


class MemoryGitHubAPI:
    """Emulate real GET/PUT of GitHub Contents, including record SHAs."""
    def __init__(self):
        self.state = None
        self.version = 0
        self.conflict_on_put = None
        self.put_calls = 0

    def get(self, url, **kwargs):
        if self.state is None:
            return Response(404)
        return Response(200, {
            "sha": "blob-" + str(self.version),
            "content": base64.b64encode(json.dumps(self.state, ensure_ascii=False).encode()).decode()
        })

    def put(self, url, **kwargs):
        self.put_calls += 1
        if self.conflict_on_put == self.put_calls:
            return Response(409)
        supplied = kwargs["json"]
        if self.state is not None and supplied.get("sha") != "blob-" + str(self.version):
            return Response(409)
        self.state = json.loads(base64.b64decode(supplied["content"]).decode())
        self.version += 1
        return Response(201, {"content": {"sha": "blob-" + str(self.version)}})


def briefing():
    return {
        "date_key": DAY, "date_bn": "মঙ্গলবার, ১ ডিসেম্বর ২০২৬",
        "business_idea": {"title": "শিক্ষার্থীর ব্যবসা", "overview": "বিনিয়োগ ও অনুমতির বিষয়",
                          "target_customer": "শিক্ষার্থী", "demand_reason": "পরিকল্পনা",
                          "validation_plan": "বাজারের চাহিদা যাচাই", "risks": "আইনি সীমাবদ্ধতা",
                          "startup_cost_myr_min": 100, "startup_cost_myr_max": 120,
                          "student_pass_warning_bn": "অনুমতি ছাড়া নয়"},
        "research_paper": {"title_bn": "সাইবার নিরাপত্তা গবেষণা", "url": "https://arxiv.org/abs/1234.5678",
                           "summary": {"overview": "সহজ গবেষণার সারাংশ", "problem_bn": "নিরাপত্তা সমস্যা",
                                       "method_bn": "গবেষণার পদ্ধতি", "key_findings": ["প্রথম", "দ্বিতীয়", "তৃতীয়"],
                                       "example_bn": "কাল্পনিক উদাহরণ", "student_takeaway_bn": "শিক্ষা",
                                       "limitations": "সীমাবদ্ধতা"}},
        "facts": [{"claim": "প্রথম তথ্য", "explanation": "প্রথম ব্যাখ্যা"},
                  {"claim": "দ্বিতীয় তথ্য", "explanation": "দ্বিতীয় ব্যাখ্যা"}],
        "learning": {
            "fact_topics": ["দৈনন্দিন বিজ্ঞান", "মহাকাশ"],
            "sentence_structure": {"pattern_en": "I feel like + V-ing"},
            "phrase": {"text_en": "Over the moon"},
            "cybersecurity_words": [
                {"word_en": "Firewall", "meaning_bn": "সুরক্ষা", "concept_bn": "নিয়ন্ত্রণ"},
                {"word_en": "Encryption", "meaning_bn": "গোপন সংকেত", "concept_bn": "তথ্য সুরক্ষা"}
            ],
        },
    }


class DeliveryLedgerTests(unittest.TestCase):
    def setUp(self):
        self.api = MemoryGitHubAPI()
        self.get = patch("delivery_state.requests.get", side_effect=self.api.get)
        self.put = patch("delivery_state.requests.put", side_effect=self.api.put)
        self.today = patch("notify.today_bangladesh", return_value=DAY)
        self.get.start()
        self.put.start()
        self.today.start()
        self.addCleanup(self.get.stop)
        self.addCleanup(self.put.stop)
        self.addCleanup(self.today.stop)
        self.store = delivery_state.GitHubLedger("owner/repo", "fake-github-token")

    def test_all_three_are_recorded_and_never_repeated(self):
        with patch("notify.send_message", side_effect=[101, 102, 103]) as send:
            self.assertEqual(notify.deliver(briefing(), self.store, "fake-telegram-token", "3", "run-1"), 3)
            self.assertEqual(send.call_count, 3)
        self.assertEqual(
            [e["status"] for e in self.api.state["messages"]],
            ["sent", "sent", "sent"])
        self.assertEqual(
            [e["message_id"] for e in self.api.state["messages"]],
            [101, 102, 103])
        with patch("notify.send_message") as send:
            self.assertEqual(notify.deliver(briefing(), self.store, "fake-telegram-token", "3", "run-2"), 0)
            send.assert_not_called()

    def test_only_second_and_third_are_retried_after_clear_429_failure(self):
        with patch("notify.send_message", side_effect=[
            101, notify.RetryableSendFailure("429: explicitly rejected")
        ]):
            with self.assertRaises(notify.RetryableSendFailure):
                notify.deliver(briefing(), self.store, "fake-token", "3", "run-1")
        self.assertEqual([x["status"] for x in self.api.state["messages"]],
                         ["sent", "retryable", "pending"])
        with patch("notify.send_message", side_effect=[202, 303]) as send:
            self.assertEqual(notify.deliver(briefing(), self.store, "fake-token", "3", "run-2"), 2)
            self.assertEqual(send.call_count, 2)
        self.assertEqual([x["message_id"] for x in self.api.state["messages"]],
                         [101, 202, 303])

    def test_ambiguous_response_is_never_retried(self):
        with patch("notify.send_message", side_effect=notify.AmbiguousSendFailure("timeout")):
            with self.assertRaises(notify.AmbiguousSendFailure):
                notify.deliver(briefing(), self.store, "fake-token", "3", "run-1")
        self.assertEqual(self.api.state["messages"][0]["status"], "uncertain")
        with patch("notify.send_message") as send:
            with self.assertRaises(delivery_state.DuplicateUnsafe):
                notify.deliver(briefing(), self.store, "fake-token", "3", "run-2")
            send.assert_not_called()

    def test_crash_after_acceptance_before_confirmation_blocks_duplicate(self):
        self.api.conflict_on_put = 2  # claim saved, 'sent' update fails
        with patch("notify.send_message", return_value=88):
            with self.assertRaises(delivery_state.LedgerError):
                notify.deliver(briefing(), self.store, "fake-token", "3", "run-1")
        self.assertEqual(self.api.state["messages"][0]["status"], "sending")
        with patch("notify.send_message") as send:
            with self.assertRaises(delivery_state.DuplicateUnsafe):
                notify.deliver(briefing(), self.store, "fake-token", "3", "run-2")
            send.assert_not_called()

    def test_cannot_change_briefing_midway_through_delivery(self):
        with patch("notify.send_message", side_effect=[
            101, notify.RetryableSendFailure("429")
        ]):
            with self.assertRaises(notify.RetryableSendFailure):
                notify.deliver(briefing(), self.store, "fake-token", "3", "run-1")
        other = briefing()
        other["business_idea"]["title"] = "ভিন্ন ব্যবসা"
        with patch("notify.send_message") as send:
            with self.assertRaises(delivery_state.DuplicateUnsafe):
                notify.deliver(other, self.store, "fake-token", "3", "run-2")
            send.assert_not_called()

    def test_github_state_unavailable_blocks_all_sends(self):
        with patch("delivery_state.requests.get", return_value=Response(500)):
            with patch("notify.send_message") as send:
                with self.assertRaises(delivery_state.LedgerError):
                    notify.deliver(briefing(), self.store, "fake-token", "3", "run-1")
                send.assert_not_called()

    def test_health_alert_is_sent_at_most_once(self):
        self.assertTrue(self.store.claim_health_alert(DAY))
        self.store.complete_health_alert(DAY, "sent")
        self.assertFalse(self.store.claim_health_alert(DAY))


if __name__ == "__main__":
    unittest.main()
