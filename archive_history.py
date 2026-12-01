"""Keep a bounded nonpersonal history of successfully sent facts, papers and ideas."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from urllib.parse import quote

import requests

FIELDS = ("facts", "papers", "businesses")


def append_history(old: object, briefing: dict) -> dict:
    previous = old if isinstance(old, dict) else {}
    facts = briefing.get("facts") or []
    paper = briefing.get("research_paper") or {}
    business = briefing.get("business_idea") or {}
    entries = {
        "facts": [str(f.get("claim", "")).strip()[:350] for f in facts if isinstance(f, dict)],
        "papers": [str(paper.get("url", "")).strip()[:300]],
        "businesses": [str(business.get("title", "")).strip()[:160]],
    }
    result = {}
    for field in FIELDS:
        values = [x for x in previous.get(field, []) if isinstance(x, str)] if isinstance(previous.get(field, []), list) else []
        for value in entries[field]:
            if value and value not in values:
                values.append(value)
        result[field] = values[-120:]
    return result


def main() -> None:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token or repo.count("/") != 1:
        raise RuntimeError("GitHub history update configuration missing")
    briefing = json.loads(Path("site/content.json").read_text(encoding="utf-8"))
    url = "https://api.github.com/repos/" + quote(repo, safe="/") + "/contents/data/history.json"
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    response = requests.get(url, headers=headers, params={"ref": "main"}, timeout=(6, 18))
    previous = {}
    sha = None
    if response.ok:
        meta = response.json()
        sha = meta.get("sha")
        raw = meta.get("content", "")
        if isinstance(raw, str):
            previous = json.loads(base64.b64decode(raw).decode("utf-8"))
    elif response.status_code != 404:
        raise RuntimeError(f"Could not access history: HTTP {response.status_code}")
    history = append_history(previous, briefing)
    payload = {
        "message": "Record successfully sent daily briefing topics",
        "branch": "main",
        "content": base64.b64encode((json.dumps(history, ensure_ascii=False, indent=2) + "\n").encode()).decode(),
    }
    if sha:
        payload["sha"] = sha
    response = requests.put(url, headers=headers, json=payload, timeout=(6, 18))
    if not response.ok:
        raise RuntimeError(f"Could not update diversity history: HTTP {response.status_code}")
    print("Today's successful facts, research source and business topic saved for future diversity.")


if __name__ == "__main__":
    main()
