"""মালয়েশিয়া-কেন্দ্রিক ব্যবসা, সাইবার গবেষণা ও দৈনিক ইংরেজি শিক্ষার তিনটি বার্তা।"""
from __future__ import annotations

import html
import json
import os
import time
from pathlib import Path

import requests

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
        f"• {safe_text(item, 250)}" for item in findings[:4]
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
        f"<b>গবেষণার মূল কথা:</b>\n{safe_text(summary.get('overview'), 1180)}\n\n"
        f"<b>কোন সমস্যার সমাধান খোঁজা হয়েছে?</b>\n{safe_text(summary.get('problem_bn'), 480)}\n\n"
        f"<b>গবেষকেরা কীভাবে কাজ করেছেন?</b>\n{safe_text(summary.get('method_bn'), 480)}\n\n"
        f"<b>মূল শেখার বিষয়:</b>\n{finding_lines}\n\n"
        f"<b>সহজ উদাহরণ:</b> {safe_text(summary.get('example_bn'), 350)}\n"
        f"<b>শিক্ষার্থীর জন্য:</b> {safe_text(summary.get('student_takeaway_bn'), 350)}\n"
        f"<b>সীমাবদ্ধতা:</b> {safe_text(summary.get('limitations'), 260)}\n"
        f"<a href=\"{esc(source)}\">মূল গবেষণাপত্র দেখুন</a>"
    )
    words_formatted = "\n".join(
        f"<b>{i}. {safe_text(word.get('word_en'), 70)}</b> — {safe_text(word.get('meaning_bn'), 90)}\n"
        f"{safe_text(word.get('concept_bn'), 210)}"
        for i, word in enumerate(words, start=1)
    )
    third_message = (
        "✨ <b>আজকের দুটি ভিন্ন ধরনের তথ্য ও ইংরেজি শেখা</b>\n"
        f"📅 {day}\n\n"
        f"<b>১. {safe_text((lesson.get('fact_topics') or ['প্রথম বিষয়'])[0], 80)}:</b> "
        f"{safe_text(facts[0].get('claim'), 175)}\n"
        f"{safe_text(facts[0].get('explanation'), 370)}\n\n"
        f"<b>২. {safe_text((lesson.get('fact_topics') or ['', 'দ্বিতীয় বিষয়'])[1], 80)}:</b> "
        f"{safe_text(facts[1].get('claim'), 175)}\n"
        f"{safe_text(facts[1].get('explanation'), 370)}\n\n"
        "📝 <b>আজকের বাক্যগঠন</b>\n"
        f"<b>{safe_text(structure.get('pattern_en'), 100)}</b>\n"
        f"<b>অর্থ:</b> {safe_text(structure.get('meaning_bn'), 150)}\n"
        f"<b>নিয়ম:</b> {safe_text(structure.get('concept_bn'), 220)}\n"
        f"<b>উদাহরণ:</b> {safe_text(structure.get('example_en'), 130)}\n"
        f"{safe_text(structure.get('example_bn'), 150)}\n\n"
        "💬 <b>আজকের ইংরেজি বাক্যাংশ</b>\n"
        f"<b>{safe_text(phrase.get('text_en'), 100)}</b>\n"
        f"<b>অর্থ:</b> {safe_text(phrase.get('meaning_bn'), 140)}\n"
        f"<b>ব্যবহার:</b> {safe_text(phrase.get('concept_bn'), 175)}\n"
        f"<b>উদাহরণ:</b> {safe_text(phrase.get('example_en'), 130)}\n"
        f"{safe_text(phrase.get('example_bn'), 140)}\n\n"
        "🛡️ <b>আজকের সাইবার নিরাপত্তার দুটি শব্দ</b>\n"
        f"{words_formatted}"
    )
    result = [business_message, paper_message, third_message]
    # Telegram HTML limit is 4096 visible characters; do not cut through tags.
    if any(len(message) > 3900 for message in result):
        raise RuntimeError("A Telegram briefing exceeds the safe 3900-character limit")
    return result


def send_message(api_url: str, chat_id: str, message: str) -> None:
    """Retry transient Telegram errors; avoid ever printing the bot token."""
    if len(message) > 3900:
        raise RuntimeError("Telegram message is too long")
    payload = {
        "chat_id": chat_id, "text": message,
        "parse_mode": "HTML", "disable_web_page_preview": True
    }
    for attempt in range(1, 4):
        try:
            response = requests.post(api_url, json=payload, timeout=(10, 30))
        except requests.RequestException as exc:
            if attempt == 3:
                raise RuntimeError(f"Telegram network failure ({type(exc).__name__}); secret hidden") from None
            time.sleep(2 ** (attempt - 1))
            continue
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.ok and isinstance(data, dict) and data.get("ok") is True:
            return
        code = data.get("error_code", response.status_code) if isinstance(data, dict) else response.status_code
        if code not in {429, 500, 502, 503, 504} or attempt == 3:
            raise RuntimeError(f"Telegram API returned HTTP {code}; secret hidden")
        params = data.get("parameters", {}) if isinstance(data, dict) else {}
        retry_after = params.get("retry_after", 0) if isinstance(params, dict) else 0
        time.sleep(min(retry_after, 30) if isinstance(retry_after, int) and retry_after > 0
                   else 2 ** (attempt - 1))


def main() -> None:
    token = required_env("TELEGRAM_BOT_TOKEN")
    chat_id = required_env("TELEGRAM_CHAT_ID")
    content = Path(__file__).resolve().parent / "site" / "content.json"
    if not content.is_file():
        raise RuntimeError("Daily briefing content not found")
    briefing = json.loads(content.read_text(encoding="utf-8"))
    messages = build_messages(briefing)
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for index, message in enumerate(messages, start=1):
        send_message(url, chat_id, message)
        print(f"Telegram message {index}/3 sent.")
    print("Sent all three Telegram notifications.")


if __name__ == "__main__":
    main()
