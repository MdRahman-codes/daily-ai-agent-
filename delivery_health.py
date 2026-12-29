"""Audit today's three Telegram delivery slots; safely resume clear failures.

At 07:00-07:29 Bangladesh time, use already published TODAY's content and
the delivery ledger to retry only pending/explicitly rejected slots.
After the morning window, send at most one Bengali health alert for the day.
Never re-send 'sending', 'uncertain', or 'sent' messages automatically.
"""
from __future__ import annotations

import os
from datetime import datetime
from urllib.parse import urlparse

import requests

import notify
from delivery_state import BDT, GitHubLedger, LedgerError, content_day, today_bangladesh


def statuses(state: dict) -> list[str]:
    return [entry.get("status", "pending") for entry in state["messages"]]


def in_morning(now: datetime) -> bool:
    clock = now.astimezone(BDT)
    return clock.hour == 7 and clock.minute < 30


def fetch_today(url: str, today: str) -> dict | None:
    """Only fetch the official Pages site; reject stale generated content."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "mdrahman-codes.github.io":
        raise LedgerError("Health check only allows the official GitHub Pages domain")
    try:
        response = requests.get(url, params={"health": today},
                                headers={"Cache-Control": "no-cache"},
                                timeout=(7, 18))
        if response.status_code == 404:
            return None
        response.raise_for_status()
        data = response.json()
        if isinstance(data, dict) and content_day(data) == today:
            return data
        return None
    except (requests.RequestException, ValueError, TypeError, LedgerError):
        print("Today's published briefing is not currently accessible or up to date.")
        return None


def build_alert(today: str, state: dict, run_url: str) -> str:
    descriptions = {
        "pending": "এখনও পাঠানো হয়নি", "sending": "পাঠানোর ফল অনিশ্চিত",
        "sent": "পাঠানো হয়েছে", "retryable": "সাময়িকভাবে প্রত্যাখ্যাত",
        "uncertain": "পাঠানো হয়ে থাকতে পারে—পুনরায় পাঠানো বন্ধ",
        "permanent_failure": "ত্রুটি—ম্যানুয়াল পরীক্ষা দরকার",
    }
    lines = [
        f"⚠️ দৈনিক বার্তা স্বাস্থ্যপরীক্ষা — {today}",
        "সকালের ৩টি তথ্যবার্তা সম্পূর্ণ পাঠানো নিশ্চিত হয়নি।",
    ]
    for i, status in enumerate(statuses(state), start=1):
        lines.append(f"{i}. {descriptions.get(status, 'অজানা অবস্থা')}")
    lines.append("ডুপ্লিকেট এড়াতে অনিশ্চিত বার্তা স্বয়ংক্রিয়ভাবে আবার পাঠানো হচ্ছে না।")
    if run_url.startswith("https://github.com/"):
        lines.append("বিস্তারিত: " + run_url)
    return "\n".join(lines)


def alert_once(store: GitHubLedger, day: str, state: dict,
               token: str, chat_id: str, run_url: str) -> bool:
    if not store.claim_health_alert(day):
        print("Health alert was already sent or has an uncertain outcome; not repeating.")
        return False
    try:
        notify.send_message(
            f"https://api.telegram.org/bot{token}/sendMessage",
            chat_id, build_alert(day, state, run_url)
        )
    except notify.RetryableSendFailure:
        store.complete_health_alert(day, "retryable")
        print("Telegram rejected the health alert due to rate limiting; a later monitor may retry.")
        raise
    except notify.PermanentSendFailure:
        store.complete_health_alert(day, "permanent_failure")
        raise
    except Exception:
        store.complete_health_alert(day, "uncertain")
        raise RuntimeError("Health alert delivery uncertain; not repeating automatically") from None
    store.complete_health_alert(day, "sent")
    print("One Bengali incomplete-delivery health alert sent and recorded.")
    return True


def check_once(store: GitHubLedger, now: datetime, briefing_url: str,
               token: str, chat_id: str, run_id: str, run_url: str,
               dry_run: bool = False) -> str:
    day = now.astimezone(BDT).date().isoformat()
    state, _ = store.read(day)
    current = statuses(state)
    print("Telegram delivery state:", ",".join(current))
    if current == ["sent"] * 3:
        print("Health check passed: all three Telegram messages confirmed.")
        return "healthy"

    safe_retry = all(status in {"pending", "retryable", "sent"} for status in current)
    if in_morning(now) and safe_retry:
        briefing = fetch_today(briefing_url, day)
        if briefing is not None:
            if dry_run:
                print("Dry-run: eligible for safe retry of missing messages; no send performed.")
                return "ready"
            print("Attempting only missing or explicitly rejected messages from published daily briefing.")
            try:
                notify.deliver(briefing, store, token, chat_id, run_id)
            except (notify.RetryableSendFailure, notify.PermanentSendFailure,
                    notify.AmbiguousSendFailure, LedgerError):
                print("Safe retry did not complete; next monitor will inspect the updated ledger.")
            refreshed, _ = store.read(day)
            if statuses(refreshed) == ["sent"] * 3:
                print("Safe recovery successful: three message identifiers are recorded.")
                return "recovered"
            return "incomplete"
        # External daily kickoff may not run at all and GitHub's schedule can
        # be delayed by hours. The 07:25 health push must independently rescue
        # a fully missing day without depending on the stale Pages website.
        # Never regenerate if a digest was already claimed elsewhere: only
        # the original content can safely resume a partially sent sequence.
        fresh_state, _ = store.read(day)
        if (fresh_state.get("digest") or
                any(item != "pending" for item in statuses(fresh_state))):
            print("Existing delivery attempt detected; no different-content fallback will be sent.")
            return "not_ready"
        if now.astimezone(BDT).minute < 20:
            print("Giving the ordinary morning workflow time to finish before offline rescue.")
            return "not_ready"
        if dry_run:
            print("Dry-run: would prepare a Gemini-independent offline briefing and attempt delivery.")
            return "offline_ready"
        from offline_briefing import create_briefing
        print("Today's Pages briefing is missing. Preparing independent, curated Bengali backup.")
        backup = create_briefing(now)
        try:
            notify.deliver(backup, store, token, chat_id, run_id)
        except (notify.RetryableSendFailure, notify.PermanentSendFailure,
                notify.AmbiguousSendFailure, LedgerError):
            print("Offline rescue did not fully complete; message-specific status was retained.")
        refreshed, _ = store.read(day)
        if statuses(refreshed) == ["sent"] * 3:
            print("Offline morning rescue successful: all three message IDs recorded.")
            return "offline_recovered"
        return "incomplete"
    if in_morning(now):
        print("One message is in-flight or uncertain; refusing a duplicate send.")
        return "uncertain"
    if now.astimezone(BDT).hour < 7:
        print("Before 07:00 Bangladesh; no alert or recovery action.")
        return "early"

    if dry_run:
        print("Dry-run: would send one late health alert, if not already sent.")
        return "dry_run"
    alert_once(store, day, state, token, chat_id, run_url)
    return "alerted"


def main() -> None:
    now = datetime.now(BDT)
    store = GitHubLedger.from_environment()
    dry_run = os.environ.get("HEALTH_DRY_RUN", "false").lower() == "true"
    url = os.environ.get(
        "BRIEFING_URL", "https://mdrahman-codes.github.io/daily-ai-agent-/content.json"
    )
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not dry_run and (not token or not chat_id):
        raise LedgerError("Telegram health-check credentials missing")
    outcome = check_once(
        store, now, url, token, chat_id,
        os.environ.get("GITHUB_RUN_ID", "health"),
        os.environ.get("GITHUB_RUN_URL", ""), dry_run=dry_run
    )
    print("Health audit outcome:", outcome)


if __name__ == "__main__":
    main()
