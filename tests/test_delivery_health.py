"""Tests for scheduled health monitoring and controlled recovery."""
import copy
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import delivery_health
from delivery_state import BDT, fresh_state


def local(hour, minute):
    return datetime(2026, 12, 1, hour, minute, tzinfo=BDT)


class FakeStore:
    def __init__(self, statuses=None):
        self.state = fresh_state("2026-12-01")
        for index, status in enumerate(statuses or ["pending"] * 3):
            self.state["messages"][index]["status"] = status

    def read(self, day):
        return copy.deepcopy(self.state), "test-sha"


class HealthTests(unittest.TestCase):
    def test_healthy_all_sent_no_alert(self):
        store=FakeStore(["sent","sent","sent"])
        with patch("delivery_health.fetch_today") as fetch:
            with patch("delivery_health.alert_once") as alert:
                result=delivery_health.check_once(
                    store,local(7,38),"https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                    "fake-token","123","run","https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(result,"healthy")
        fetch.assert_not_called()
        alert.assert_not_called()

    def test_retry_eligible_only_in_morning(self):
        store=FakeStore(["sent","retryable","pending"])
        valid={"date_key":"2026-12-01"}
        def recover(*args):
            for record in store.state["messages"]:
                record["status"]="sent"
        with patch("delivery_health.fetch_today", return_value=valid):
            with patch("delivery_health.notify.deliver", side_effect=recover) as resend:
                outcome=delivery_health.check_once(
                    store,local(7,25),"https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                    "fake-token","123","run","https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(outcome,"recovered")
        self.assertEqual(resend.call_count,1)

    def test_ambiguous_message_prevents_health_retry(self):
        store=FakeStore(["sent","uncertain","pending"])
        with patch("delivery_health.notify.deliver") as resend:
            outcome=delivery_health.check_once(
                store,local(7,25),"https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                "fake-token","123","run","https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(outcome,"uncertain")
        resend.assert_not_called()

    def test_after_0730_alerts_not_resend(self):
        store=FakeStore(["sent","retryable","pending"])
        with patch("delivery_health.notify.deliver") as resend:
            with patch("delivery_health.alert_once",return_value=True) as alert:
                outcome=delivery_health.check_once(
                    store,local(7,38),"https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                    "fake-token","123","run","https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(outcome,"alerted")
        resend.assert_not_called()
        alert.assert_called_once()

    def test_before_seven_no_alert(self):
        with patch("delivery_health.alert_once") as alert:
            status=delivery_health.check_once(
                FakeStore(),local(6,50),"https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                "fake-token","123","run","https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(status,"early")
        alert.assert_not_called()

    def test_dry_run_never_sends(self):
        store=FakeStore()
        with patch("delivery_health.fetch_today",return_value={"date_key":"2026-12-01"}):
            with patch("delivery_health.notify.deliver") as send:
                self.assertEqual(delivery_health.check_once(
                    store,local(7,25),"https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                    "fake-token","123","run","https://github.com/owner/repo/actions/runs/1",
                    dry_run=True),"ready")
                send.assert_not_called()

    def test_missing_pages_gets_offline_rescue_at_0725(self):
        store = FakeStore()
        def persist_three(briefing, *_args):
            self.assertEqual(briefing["content_origin"], "curated_offline_backup")
            for entry in store.state["messages"]:
                entry["status"] = "sent"
        with patch("delivery_health.fetch_today", return_value=None):
            with patch("offline_briefing.create_briefing", return_value={
                "date_key": "2026-12-01",
                "content_origin": "curated_offline_backup"
            }) as content:
                with patch("delivery_health.notify.deliver", side_effect=persist_three) as send:
                    result = delivery_health.check_once(
                        store, local(7,25),
                        "https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                        "fake-token", "123", "run", "https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(result, "offline_recovered")
        content.assert_called_once()
        send.assert_called_once()

    def test_health_fallback_never_regenerates_after_partial_send(self):
        store = FakeStore(["sent", "pending", "pending"])
        with patch("delivery_health.fetch_today", return_value=None):
            with patch("offline_briefing.create_briefing") as fallback:
                with patch("delivery_health.notify.deliver") as send:
                    outcome = delivery_health.check_once(
                        store, local(7,25),
                        "https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                        "fake-token", "123", "run", "https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(outcome, "not_ready")
        fallback.assert_not_called()
        send.assert_not_called()

    def test_early_health_audit_does_not_generate_offline(self):
        store = FakeStore()
        with patch("delivery_health.fetch_today", return_value=None):
            with patch("offline_briefing.create_briefing") as fallback:
                outcome = delivery_health.check_once(
                    store, local(7,12),
                    "https://mdrahman-codes.github.io/daily-ai-agent-/content.json",
                    "fake-token", "123", "run", "https://github.com/owner/repo/actions/runs/1")
        self.assertEqual(outcome, "not_ready")
        fallback.assert_not_called()

    def test_alert_explains_every_slot_in_bengali(self):
        text=delivery_health.build_alert(
            "2026-12-01",FakeStore(["sent","uncertain","pending"]).state,
            "https://github.com/owner/repo/actions/runs/1")
        self.assertIn("পাঠানো হয়েছে",text)
        self.assertIn("অনিশ্চিত",text)
        self.assertIn("এখনও পাঠানো হয়নি",text)

    def test_reject_untrusted_briefing_url(self):
        with self.assertRaises(Exception):
            delivery_health.fetch_today("http://localhost/content.json","2026-12-01")

    @patch("delivery_health.requests.get")
    def test_stale_pages_content_is_never_sent(self, get):
        response=type("R", (), {"status_code":200, "raise_for_status":lambda self:None,
                                "json":lambda self:{"date_key":"2026-11-30"}})()
        get.return_value=response
        self.assertIsNone(delivery_health.fetch_today(
            "https://mdrahman-codes.github.io/daily-ai-agent-/content.json","2026-12-01"))


if __name__ == "__main__":
    unittest.main()
