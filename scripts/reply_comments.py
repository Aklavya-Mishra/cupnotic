#!/usr/bin/env python3
"""
Reply to new comments on recent reels: "correct" or "nope" against the reel's answer.
On lucky-draw reels (caption has "LUCKY DRAW") every answer gets the same neutral "locked in" reply.

One Graph API call reads the account username plus the recent reels with their top-level comments
and the usernames of each comment's replies. A comment already replied to by the account is
skipped, so the bot keeps no state and a rerun never double-replies.

Answers come from the REPLY_ANSWERS secret (built locally by scripts/build_answers.py), keyed by
reel id; reel id -> media id comes from the posted*.json records. Reels with no answer get no replies.
The repo is public, so logs show only counts, never comment text or usernames.

Env:
  IG_USER_ID, IG_ACCESS_TOKEN   token needs instagram_manage_comments
  REPLY_ANSWERS                 JSON {reel_id: {"kind": ..., ...}}
  GRAPH_API_VERSION             default v23.0
  REPLY_DAYS                    only reels this many days old or newer (default 14)
  MAX_REPLIES                   per run (default 25)

  python scripts/reply_comments.py            # reply
  python scripts/reply_comments.py --dry-run  # decide replies, post nothing
"""
import argparse
import json
import os
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reply_lines import REPLIES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE_FILES = ["posted.json", "posted_trials.json", "posted_merges.json",
               "posted_races.json", "posted_survives.json"]
REPLY_DAYS = float(os.environ.get("REPLY_DAYS", "14"))
MAX_REPLIES = int(os.environ.get("MAX_REPLIES", "25"))
MEDIA_LIMIT = 20
PAUSE_S = (2, 5)  # random pause between replies, so bursts look less robotic

NUM_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
KEYCAP = re.compile(r"([0-9])️?⃣")
VS = re.compile(r"[️︎‍]")  # emoji variation selectors / joiners


class ApiError(Exception):
    pass


def check(resp):
    if not resp.ok:
        raise ApiError(f"API error {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def norm(text):
    """Lowercase words separated by single spaces, padded so ' term ' matches whole words."""
    text = KEYCAP.sub(r" \1 ", VS.sub("", text.lower()))
    return " " + " ".join(re.findall(r"[a-z0-9]+", text)) + " "


def has(text_norm, raw, term):
    term = VS.sub("", term.lower())
    if not re.search(r"[a-z0-9]", term):  # emoji: plain substring
        return term in VS.sub("", raw)
    return f" {' '.join(re.findall(r'[a-z0-9]+', term))} " in text_norm


def numbers(text_norm):
    words = text_norm.split()
    return {NUM_WORDS.get(w, w.lstrip("0") or "0") for w in words if w.isdigit() or w in NUM_WORDS} | \
        {m for w in words for m in re.findall(r"^(\d+)(?:st|nd|rd|th)$", w)}


def verdict(answer, text):
    """'correct', 'wrong' or 'nudge' (puzzle comment with no guess in it)."""
    t = norm(text)
    if answer["kind"] == "puzzle":
        want = answer["answer"]
        if all(a.isdigit() for a in want):
            got = numbers(t)
            if not got:
                return "nudge"
            return "correct" if got == set(want) else "wrong"
        # grid cells (d2), words (may, jaipur): "d 2" and "d-2" count as d2
        joined = re.sub(r"\b([a-z]) (\d{1,2})\b", r"\1\2", t)
        return "correct" if all(f" {a} " in joined for a in want) else "wrong"
    # merge / race / survive: drop the runner-up names first, so "non veg" never counts as "veg"
    for term in answer.get("lose", []):
        t = t.replace(f" {' '.join(re.findall(r'[a-z0-9]+', term))} ", " ") if re.search(r"[a-z0-9]", term) else t
    return "correct" if any(has(t, text, w) for w in answer["win"]) else "wrong"


def line_of(reply_text):
    """A posted reply without its leading @mention."""
    return re.sub(r"^@\S+\s*", "", reply_text).strip()


def pick(lines, used):
    """Random line not yet used under this reel; once all are used, any line. Marks it used."""
    fresh = [l for l in lines if l not in used] or lines
    line = random.choice(fresh)
    used.add(line)
    return line


def media_index():
    """media_id -> reel id, from every posted*.json record."""
    out = {}
    for name in STATE_FILES:
        path = ROOT / name
        if path.exists():
            for e in json.loads(path.read_text(encoding="utf-8")):
                if e.get("media_id"):
                    out[e["media_id"]] = e["id"]
    return out


def fetch(ig_user, token, ver):
    """(own username, [media with comments]) in one call; comment pages past the first are followed."""
    comment_fields = "id,text,username,timestamp,replies{username,text}"
    data = check(requests.get(f"https://graph.facebook.com/{ver}/{ig_user}", params={
        "fields": f"username,media.limit({MEDIA_LIMIT}){{id,timestamp,comments.limit(50){{{comment_fields}}}}}",
        "access_token": token}, timeout=60))
    media = data.get("media", {}).get("data", [])
    for m in media:
        block = m.get("comments", {})
        comments = list(block.get("data", []))
        nxt, pages = block.get("paging", {}).get("next"), 0
        while nxt and pages < 10:
            page = check(requests.get(nxt, timeout=60))
            comments += page.get("data", [])
            nxt, pages = page.get("paging", {}).get("next"), pages + 1
        m["comments"] = comments
    return data["username"], media


def draw_reels():
    """Reel ids whose caption runs the lucky draw: the bot must not say right or wrong there."""
    path = ROOT / "posts.json"
    if not path.exists():  # without it every draw reel would get right/wrong replies
        sys.exit("posts.json missing: cannot tell which reels run the lucky draw")
    return {p["id"] for p in json.loads(path.read_text(encoding="utf-8")) if "LUCKY DRAW" in p.get("caption", "")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    env = {k: os.environ.get(k) for k in ("IG_USER_ID", "IG_ACCESS_TOKEN", "REPLY_ANSWERS")}
    missing = [k for k, v in env.items() if not v]
    if missing:
        sys.exit(f"missing env: {', '.join(missing)}")
    ver = os.environ.get("GRAPH_API_VERSION", "v23.0")
    answers = json.loads(env["REPLY_ANSWERS"])
    by_media = media_index()
    draws = draw_reels()

    me, media = fetch(env["IG_USER_ID"], env["IG_ACCESS_TOKEN"], ver)
    cutoff = datetime.now(timezone.utc) - timedelta(days=REPLY_DAYS)
    todo, stats = [], {"reels": 0, "no_answer": 0, "already": 0}
    used = {}  # media id -> reply lines already posted under that reel
    for m in media:
        if datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") < cutoff:
            continue
        answer = answers.get(by_media.get(m["id"], ""))
        if not answer:
            stats["no_answer"] += 1
            continue
        stats["reels"] += 1
        used[m["id"]] = {line_of(r.get("text", "")) for c in m["comments"]
                         for r in c.get("replies", {}).get("data", []) if r.get("username") == me}
        for c in m["comments"]:
            if c.get("username") == me:
                continue
            if any(r.get("username") == me for r in c.get("replies", {}).get("data", [])):
                stats["already"] += 1
                continue
            todo.append((c, answer, m["id"], by_media.get(m["id"]) in draws))

    todo.sort(key=lambda x: x[0].get("timestamp", ""))  # oldest first
    done = {"correct": 0, "wrong": 0, "nudge": 0, "locked": 0, "failed": 0}
    for i, (c, answer, media_id, is_draw) in enumerate(todo[:MAX_REPLIES]):
        v = verdict(answer, c.get("text", ""))
        if is_draw and v != "nudge":  # lucky-draw reel: keep the answer secret until the draw
            v = "locked"
        lines = REPLIES[answer["kind"]].get(v) or REPLIES["puzzle"][v]
        message = f"@{c['username']} {pick(lines, used[media_id])}"
        if args.dry_run:
            done[v] += 1
            continue
        if i:
            time.sleep(random.uniform(*PAUSE_S))
        try:
            check(requests.post(f"https://graph.facebook.com/{ver}/{c['id']}/replies", data={
                "message": message, "access_token": env["IG_ACCESS_TOKEN"]}, timeout=30))
            done[v] += 1
        except ApiError as e:
            done["failed"] += 1
            print(f"WARNING: reply to comment {c['id']} failed: {e}")

    left = max(0, len(todo) - MAX_REPLIES)
    print(f"{'DRY RUN ' if args.dry_run else ''}reels checked {stats['reels']} "
          f"(skipped without answer {stats['no_answer']}), already replied {stats['already']}, "
          f"replies {done}, left for next run {left}")
    if done["failed"] and not sum(done[k] for k in ("correct", "wrong", "nudge", "locked")):
        sys.exit(1)


if __name__ == "__main__":
    main()
