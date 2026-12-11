"""মালয়েশিয়া-কেন্দ্রিক ব্যবসা, সাইবার গবেষণা ও দৈনিক ইংরেজি শিক্ষার তিনটি বার্তা।"""
from __future__ import annotations

import html
import json
import os
import time
from datetime import datetime
from pathlib import Path

import requests

from delivery_state import GitHubLedger, DuplicateUnsafe, LedgerError, content_day, messages_hash, today_bangladesh

DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Required secret missing: {name}")
    return value


def esc(value: object) -> str:
    return html.escape(str(value if value is not None else "তথ্য দেওয়া হয়নি"), quote=True)


def safe_text(value: object, limit: int = 1000) -> str:
    content = str(value if value is not None else "তথ্য দেওয়া হয়নি").strip()
    if len(content) > limit:
        content = content[:limit - 1].rstrip() + "…"
    return esc(content)


def money(value: object) -> str:
    if type(value) not in (int, float):
        return "হিসাব পাওয়া যায়নি"
    return "RM " + f"{value:,.0f}".translate(DIGITS)


def percentage(value: object) -> str:
    if type(value) not in (int, float):
        return "হিসাব পাওয়া যায়নি"
    return f"{value:.1f}".translate(DIGITS) + "%"


def build_messages(data: dict) -> list[str]:
    """Build 3 safely sized Telegram HTML messages; no chatbot buttons."""
    business = data.get("business_idea") or {}
    paper = data.get("research_paper") or {}
    summary = paper.get("summary") or {}
    facts = data.get("facts") or []
    lesson = data.get("learning") or {}
    structure = lesson.get("sentence_structure") or {}
    phrase = lesson.get("phrase") or {}
    words = lesson.get("cybersecurity_words") or []
    if not isinstance(facts, list) or len(facts) != 2:
        raise RuntimeError("Exactly two facts are required")
    if not isinstance(words, list) or len(words) != 2:
        raise RuntimeError("Exactly two cybersecurity vocabulary words are required")
    if not structure.get("pattern_en") or not phrase.get("text_en"):
        raise RuntimeError("Daily sentence structure and phrase are required")
    day = safe_text(data.get("date_bn") or "সর্বশেষ প্রকাশিত তথ্য", 70)
    budget = f"{money(business.get('startup_cost_myr_min'))} – {money(business.get('startup_cost_myr_max'))}"
    source = str(paper.get("url") or "")
    if not source.startswith("https://"):
        source = "https://arxiv.org"
    findings = summary.get("key_findings") or []
    if not isinstance(findings, list):
        findings = []
    finding_lines = "\n".join(
        f"• {safe_text(item, 180)}" for item in findings[:4]
    )
    business_message = (
        "💡 <b>মালয়েশিয়ায় শিক্ষার্থীর জন্য আজকের ব্যবসার পরিকল্পনা</b>\n"
        f"📅 {day}\n"
        f"<b>{safe_text(business.get('title'), 145)}</b>\n\n"
        f"{safe_text(business.get('overview'), 650)}\n\n"
        f"<b>সম্ভাব্য ক্রেতা:</b> {safe_text(business.get('target_customer'), 170)}\n"
        f"<b>চাহিদার কারণ:</b> {safe_text(business.get('demand_reason'), 230)}\n"
        f"<b>অনুমতি পাওয়ার আগে যাচাই:</b> {safe_text(business.get('validation_plan'), 230)}\n"
        f"<b>সম্ভাব্য প্রাথমিক খরচ:</b> {budget} (মালয়েশিয়ান রিঙ্গিত)\n"
        f"<b>উদাহরণভিত্তিক মাসিক লাভ/ক্ষতি:</b> {money(business.get('illustrative_monthly_net_profit_myr'))}\n"
        f"<b>অনুমানভিত্তিক মাসিক লাভের হার:</b> {percentage(business.get('illustrative_monthly_roi_percent'))}\n"
        f"<b>প্রধান ঝুঁকি:</b> {safe_text(business.get('risks'), 200)}\n\n"
        f"⚠️ <b>আইনগত শর্ত:</b> {safe_text(business.get('student_pass_warning_bn'), 570)}\n"
        "<i>এগুলো বাজার যাচাইবিহীন হিসাব। ব্যবসা শুরুর অনুমতি বা লাভের নিশ্চয়তা নয়।</i>"
    )
    paper_message = (
        "🔐 <b>আজকের সাইবার নিরাপত্তা গবেষণা — সহজ বাংলা</b>\n"
        f"📅 {day}\n"
        f"<b>{safe_text(paper.get('title_bn') or summary.get('title_bn'), 260)}</b>\n\n"
        f"<b>গবেষণার মূল কথা:</b>\n{safe_text(summary.get('overview'), 870)}\n\n"
        f"<b>কোন সমস্যার সমাধান খোঁজা হয়েছে?</b>\n{safe_text(summary.get('problem_bn'), 340)}\n\n"
        f"<b>গবেষকেরা কীভাবে কাজ করেছেন?</b>\n{safe_text(summary.get('method_bn'), 340)}\n\n"
        f"<b>মূল শেখার বিষয়:</b>\n{finding_lines}\n\n"
        f"<b>সহজ উদাহরণ:</b> {safe_text(summary.get('example_bn'), 240)}\n"
        f"<b>শিক্ষার্থীর জন্য:</b> {safe_text(summary.get('student_takeaway_bn'), 220)}\n"
        f"<b>সীমাবদ্ধতা:</b> {safe_text(summary.get('limitations'), 180)}\n"
        f"<a href=\"{esc(source)}\">মূল গবেষণাপত্র দেখুন</a>"
    )
    words_formatted = "\n".join(
        f"<b>{i}. {safe_text(word.get('word_en'), 60)}</b> — {safe_text(word.get('meaning_bn'), 75)}\n"
        f"{safe_text(word.get('concept_bn'), 130)}"
        for i, word in enumerate(words, start=1)
    )
    third_message = (
        "✨ <b>আজকের দুটি ভিন্ন ধরনের তথ্য ও ইংরেজি শেখা</b>\n"
        f"📅 {day}\n\n"
        f"<b>১. {safe_text((lesson.get('fact_topics') or ['প্রথম বিষয়'])[0], 55)}:</b> "
        f"{safe_text(facts[0].get('claim'), 145)}\n"
        f"{safe_text(facts[0].get('explanation'), 270)}\n\n"
        f"<b>২. {safe_text((lesson.get('fact_topics') or ['', 'দ্বিতীয় বিষয়'])[1], 55)}:</b> "
        f"{safe_text(facts[1].get('claim'), 145)}\n"
        f"{safe_text(facts[1].get('explanation'), 270)}\n\n"
        "📝 <b>আজকের বাক্যগঠন</b>\n"
        f"<b>{safe_text(structure.get('pattern_en'), 80)}</b>\n"
        f"<b>অর্থ:</b> {safe_text(structure.get('meaning_bn'), 120)}\n"
        f"<b>নিয়ম:</b> {safe_text(structure.get('concept_bn'), 150)}\n"
        f"<b>উদাহরণ:</b> {safe_text(structure.get('example_en'), 100)}\n"
        f"{safe_text(structure.get('example_bn'), 100)}\n\n"
        "💬 <b>আজকের ইংরেজি বাক্যাংশ</b>\n"
        f"<b>{safe_text(phrase.get('text_en'), 70)}</b>\n"
        f"<b>অর্থ:</b> {safe_text(phrase.get('meaning_bn'), 110)}\n"
        f"<b>ব্যবহার:</b> {safe_text(phrase.get('concept_bn'), 130)}\n"
        f"<b>উদাহরণ:</b> {safe_text(phrase.get('example_en'), 110)}\n"
        f"{safe_text(phrase.get('example_bn'), 100)}\n\n"
        "🛡️ <b>আজকের সাইবার নিরাপত্তার দুটি শব্দ</b>\n"
        f"{words_formatted}"
    )
    result = [business_message, paper_message, third_message]
    # Telegram HTML limit is 4096 visible characters; do not cut through tags.
    if any(len(message) > 3900 for message in result):
        raise RuntimeError("A Telegram briefing exceeds the safe 3900-character limit")
    return result



class RetryableSendFailure(RuntimeError):
    """Telegram explicitly rejected the send and it is safe to try later."""


class PermanentSendFailure(RuntimeError):
    """Telegram rejected the message with a non-retryable error."""


class AmbiguousSendFailure(RuntimeError):
    """Telegram may have received the message; do NOT automatically send again."""


def send_message(api_url: str, chat_id: str, message: str) -> int:
    """Return Telegram's confirmed message ID.

    Retry *only* an explicit HTTP 429 response (Telegram rejected this request).
    A timeout, connection failure or server 5xx may occur after acceptance,
    so blindly retrying can produce duplicate SMS.
    """
    if len(message) > 3900:
        raise PermanentSendFailure("Telegram message is too long")
    payload = {
        "chat_id": chat_id, "text": message,
        "parse_mode": "HTML", "disable_web_page_preview": True
    }
    for attempt in range(1, 4):
        try:
            response = requests.post(api_url, json=payload, timeout=(10, 30))
        except requests.RequestException:
            raise AmbiguousSendFailure(
                "Telegram response not confirmed; automated resend blocked to avoid duplicates"
            ) from None
        try:
            data = response.json()
        except (ValueError, TypeError):
            raise AmbiguousSendFailure("Telegram returned unreadable response; automated resend blocked") from None
        if not isinstance(data, dict):
            raise AmbiguousSendFailure("Telegram returned invalid response; automated resend blocked")
        if response.ok and data.get("ok") is True:
            result = data.get("result")
            message_id = result.get("message_id") if isinstance(result, dict) else None
            if type(message_id) is not int:
                raise AmbiguousSendFailure(
                    "Telegram accepted request but message identifier was missing; retry blocked"
                )
            return message_id
        code = data.get("error_code", response.status_code)
        if code == 429 and not data.get("ok"):
            if attempt == 3:
                raise RetryableSendFailure("Telegram rate limit persisted after three explicit rejections")
            parameters = data.get("parameters", {})
            retry_after = parameters.get("retry_after", 0) if isinstance(parameters, dict) else 0
            time.sleep(min(retry_after, 30) if isinstance(retry_after, int) and retry_after > 0
                       else 2 ** (attempt - 1))
            continue
        if isinstance(code, int) and 500 <= code < 600:
            raise AmbiguousSendFailure(
                f"Telegram HTTP {code}; delivery may have succeeded, automated retry blocked"
            )
        if isinstance(code, int) and 400 <= code < 500:
            raise PermanentSendFailure(f"Telegram explicitly rejected this message (HTTP {code})")
        raise AmbiguousSendFailure("Telegram response did not confirm delivery; retry blocked")
    raise RetryableSendFailure("Telegram request was not accepted")


def deliver(briefing: dict, store: GitHubLedger, token: str,
            chat_id: str, run_id: str) -> int:
    """Send only unconfirmed/retryable slots, never repeat a confirmed slot."""
    messages = build_messages(briefing)
    day = content_day(briefing)
    if day != today_bangladesh():
        raise LedgerError("Refusing to send a stale or future dated briefing")
    digest = messages_hash(messages)
    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    newly_sent = 0
    for index, message in enumerate(messages):
        if not store.claim(day, digest, index, run_id):
            print(f"Telegram message {index + 1}/3 already delivered; skipping duplicate.")
            continue
        try:
            message_id = send_message(api_url, chat_id, message)
        except RetryableSendFailure:
            store.complete(day, index, run_id, "retryable")
            print(f"Telegram message {index + 1}/3 explicitly rejected temporarily; safe to retry later.")
            raise
        except PermanentSendFailure:
            store.complete(day, index, run_id, "permanent_failure")
            print(f"Telegram message {index + 1}/3 permanently rejected; manual review required.")
            raise
        except AmbiguousSendFailure:
            store.complete(day, index, run_id, "uncertain")
            print(f"Telegram message {index + 1}/3 has uncertain delivery; automatic retry prohibited.")
            raise
        except Exception:
            # No guess: the provider might have received the request.
            # If this persistence fails the 'sending' intent still blocks retries.
            store.complete(day, index, run_id, "uncertain")
            raise RuntimeError("Unknown send outcome; manual reconciliation required") from None
        # Persistence must succeed before we report successful delivery. A
        # failed commit leaves 'sending', forcing operator review, not a duplicate.
        store.complete(day, index, run_id, "sent", message_id)
        newly_sent += 1
        print(f"Telegram message {index + 1}/3 sent and recorded.")
    print("All three Telegram delivery slots are confirmed.")
    return newly_sent


def enforce_automatic_morning_window(now: datetime | None = None,
                                     sleep_fn=None) -> None:
    """Only automated daily sends: 07:00–07:29:59 in Bangladesh.

    External scheduler may invoke an automation at 06:57, despite a 07:02
    schedule. Prepare the content early but wait before Telegram delivery.
    Explicit recovery workflows omit DAILY_MORNING_ONLY.
    """
    from delivery_state import BDT
    clock = (now or datetime.now(BDT)).astimezone(BDT)
    if clock.hour == 7 and clock.minute < 30:
        return
    if clock.hour == 6 and clock.minute >= 50:
        seconds = (clock.replace(hour=7, minute=0, second=0, microsecond=0) - clock).total_seconds()
        print("Early briefing finished. Waiting for 07:00 Bangladesh before Telegram delivery.")
        (sleep_fn or time.sleep)(seconds)
        return
    raise RuntimeError(
        "Automatic Telegram delivery is outside the 07:00–07:30 Bangladesh window; "
        "manual catch-up uses a separate recovery workflow."
    )



def main() -> None:
    token = required_env("TELEGRAM_BOT_TOKEN")
    chat_id = required_env("TELEGRAM_CHAT_ID")
    content = Path(__file__).resolve().parent / "site" / "content.json"
    if not content.is_file():
        raise RuntimeError("Daily briefing content not found")
    briefing = json.loads(content.read_text(encoding="utf-8"))
    store = GitHubLedger.from_environment()  # mandatory: do not send without persistent state
    if os.environ.get("DAILY_MORNING_ONLY", "").lower() == "true":
        enforce_automatic_morning_window()
    deliver(briefing, store, token, chat_id, os.environ.get("GITHUB_RUN_ID", "manual"))


if __name__ == "__main__":
    main()
