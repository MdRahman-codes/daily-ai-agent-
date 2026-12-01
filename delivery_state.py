"""Durable per-message delivery ledger in GitHub Contents API.

At-most-once *automatic* sending: write an intent before contacting Telegram;
on an ambiguous response never retry automatically. Telegram's sendMessage has
no idempotency token, so exactly-once delivery cannot be promised.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests

BDT = timezone(timedelta(hours=6))
STATES = {"pending", "sending", "sent", "retryable", "uncertain", "permanent_failure"}
NUMBER_OF_MESSAGES = 3


class LedgerError(RuntimeError):
    pass


class DuplicateUnsafe(LedgerError):
    pass


def today_bangladesh() -> str:
    return datetime.now(BDT).date().isoformat()


def content_day(content: dict) -> str:
    """Use the internal date (rather than the translated public date)."""
    iso = content.get("date_key")
    if iso is not None:
        try:
            return datetime.strptime(iso, "%Y-%m-%d").date().isoformat()
        except (ValueError, TypeError):
            raise LedgerError("Invalid briefing date_key") from None
    try:
        return datetime.strptime(content["date"], "%A, %d %B %Y").date().isoformat()
    except (KeyError, TypeError, ValueError):
        raise LedgerError("Briefing needs a valid original date") from None


def messages_hash(messages: list[str]) -> str:
    if len(messages) != NUMBER_OF_MESSAGES:
        raise LedgerError("Expected exactly three Telegram messages")
    return hashlib.sha256(json.dumps(messages, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def fresh_state(day: str) -> dict:
    return {
        "date": day, "version": 1, "digest": None,
        "messages": [{"status": "pending", "attempts": 0, "message_id": None}
                     for _ in range(NUMBER_OF_MESSAGES)],
        "health_alert": {"status": "pending"},
    }


def _validate_state(data: object, day: str) -> dict:
    if not isinstance(data, dict) or data.get("date") != day:
        raise LedgerError("Delivery history has a different date or invalid format")
    entries = data.get("messages")
    if not isinstance(entries, list) or len(entries) != NUMBER_OF_MESSAGES:
        raise LedgerError("Delivery history must contain exactly three message slots")
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("status") not in STATES:
            raise LedgerError("Invalid Telegram delivery status stored in history")
    return data


class GitHubLedger:
    def __init__(self, repository: str, token: str, branch: str = "main"):
        if not token or repository.count("/") != 1:
            raise LedgerError("GitHub delivery-state credentials are missing")
        self.repository = repository
        self.branch = branch
        self.api = "https://api.github.com/repos/" + quote(repository, safe="/")
        self.headers = {"Authorization": "Bearer " + token,
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"}

    @classmethod
    def from_environment(cls) -> "GitHubLedger":
        return cls(os.environ.get("GITHUB_REPOSITORY", ""),
                   os.environ.get("GITHUB_TOKEN", ""))

    def _url(self, day: str) -> str:
        try:
            datetime.strptime(day, "%Y-%m-%d")
        except ValueError:
            raise LedgerError("Invalid delivery date")
        return self.api + "/contents/data/deliveries/" + day + ".json"

    def read(self, day: str) -> tuple[dict, str | None]:
        try:
            r = requests.get(self._url(day), headers=self.headers,
                             params={"ref": self.branch}, timeout=(7, 15))
        except requests.RequestException:
            raise LedgerError("GitHub delivery history is unreachable; refusing an untracked send") from None
        if r.status_code == 404:
            return fresh_state(day), None
        if not r.ok:
            raise LedgerError(f"GitHub delivery history returned HTTP {r.status_code}")
        try:
            record = r.json()
            if not isinstance(record, dict) or not record.get("sha"):
                raise ValueError()
            content = base64.b64decode(record["content"], validate=False).decode("utf-8")
            state = _validate_state(json.loads(content), day)
            return state, record["sha"]
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            raise LedgerError("Corrupted delivery ledger; refusing to send") from None

    def write(self, day: str, state: dict, sha: str | None, reason: str) -> None:
        _validate_state(state, day)
        content = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        payload = {
            "message": f"Record Telegram delivery {day}: {reason}",
            "branch": self.branch,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha
        try:
            r = requests.put(self._url(day), headers=self.headers, json=payload, timeout=(7, 18))
        except requests.RequestException:
            raise LedgerError("Could not persist delivery state; refusing to send or retry") from None
        if not r.ok:
            # Including 409/422: a concurrent worker may have written first.
            # Fail closed; the next job will reread the authoritative state.
            raise LedgerError(f"GitHub did not confirm delivery-state commit (HTTP {r.status_code})")

    def claim(self, day: str, digest: str, index: int, run_id: str) -> bool:
        """Persist an 'in flight' marker before any Telegram request.

        True means the caller owns one send attempt. False means already sent.
        """
        if index not in range(NUMBER_OF_MESSAGES):
            raise LedgerError("Invalid message index")
        state, sha = self.read(day)
        current_hash = state.get("digest")
        if current_hash and current_hash != digest:
            raise DuplicateUnsafe("A different briefing was already recorded for this date")
        entry = state["messages"][index]
        status = entry["status"]
        if status == "sent":
            return False
        if status in ("sending", "uncertain"):
            raise DuplicateUnsafe(f"Telegram message {index + 1} may already have been delivered; manual review required")
        if status == "permanent_failure":
            raise LedgerError(f"Telegram message {index + 1} was rejected permanently; manual review required")
        if entry.get("attempts", 0) >= 3:
            raise LedgerError(f"Telegram message {index + 1} exhausted safe recovery attempts")
        state = copy.deepcopy(state)
        state["digest"] = digest
        entry = state["messages"][index]
        entry.update(status="sending", attempts=entry.get("attempts", 0) + 1,
                     run_id=run_id, updated_at=datetime.now(BDT).isoformat())
        self.write(day, state, sha, f"message {index + 1} claimed")
        return True

    def complete(self, day: str, index: int, run_id: str, status: str,
                 message_id: int | None = None) -> None:
        if status not in ("sent", "retryable", "uncertain", "permanent_failure"):
            raise LedgerError("Invalid delivery completion status")
        state, sha = self.read(day)
        entry = state["messages"][index]
        if entry["status"] != "sending" or entry.get("run_id") != run_id:
            raise DuplicateUnsafe("Delivery ownership changed; refusing unsafe state overwrite")
        state = copy.deepcopy(state)
        state["messages"][index].update(
            status=status, message_id=message_id if status == "sent" else None,
            updated_at=datetime.now(BDT).isoformat())
        self.write(day, state, sha, f"message {index + 1} {status}")

    def claim_health_alert(self, day: str) -> bool:
        state, sha = self.read(day)
        current = state.get("health_alert") or {}
        if current.get("status") in ("sending", "sent", "uncertain", "permanent_failure"):
            return False
        state = copy.deepcopy(state)
        state["health_alert"] = {"status": "sending", "updated_at": datetime.now(BDT).isoformat()}
        self.write(day, state, sha, "health alert claimed")
        return True

    def complete_health_alert(self, day: str, status: str) -> None:
        state, sha = self.read(day)
        if (state.get("health_alert") or {}).get("status") != "sending":
            raise DuplicateUnsafe("Health alert was modified concurrently")
        state = copy.deepcopy(state)
        state["health_alert"].update(status=status, updated_at=datetime.now(BDT).isoformat())
        self.write(day, state, sha, f"health alert {status}")
