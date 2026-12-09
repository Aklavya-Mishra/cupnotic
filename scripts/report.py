#!/usr/bin/env python3
"""
Insights of every post and reel.

Daily (GitHub Actions): send a WhatsApp summary that lists reels which are 7+ days old and still
under 500 views, so they can be archived by hand in the Instagram app (the API cannot archive).
The repo is public, so in Actions nothing is written to disk and no numbers are printed to the log.

Local (--csv-only): save every post's insights to insights/ (gitignored) for content analysis:
insights/insights_YYYY-MM-DD.csv (a dated snapshot) and insights/latest.csv.

Env:
  IG_USER_ID, IG_ACCESS_TOKEN   token needs instagram_manage_insights
  GRAPH_API_VERSION             default v23.0
  WHATSAPP_TOKEN                system user token with whatsapp_business_messaging
  WHATSAPP_PHONE_NUMBER_ID      sender phone number ID (Cloud API)
  WHATSAPP_TO                   recipient, country code + number, no +
  WHATSAPP_TEMPLATE             default daily_report
  WHATSAPP_LANG                 default en
  LOW_VIEWS                     default 500
  LOW_AGE_DAYS                  default 7

  python scripts/report.py             # send WhatsApp
  python scripts/report.py --dry-run   # build the message, send nothing
  python scripts/report.py --csv-only  # local: write insights/*.csv, no message

A reel is flagged once: its media id goes to reported_low.json only after WhatsApp accepted the
message. Reels that do not fit in one message are flagged in the next reports.
"""
import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CSV_DIR = ROOT / "insights"
REPORTED = ROOT / "reported_low.json"
STATE_FILES = {"puzzle": ROOT / "posted.json", "merge": ROOT / "posted_merges.json",
               "race": ROOT / "posted_races.json", "survive": ROOT / "posted_survives.json",
               "trial": ROOT / "posted_trials.json"}
IST = timezone(timedelta(hours=5, minutes=30))

sys.path.insert(0, str(Path(__file__).resolve().parent))
from envfile import load_env  # noqa: E402

load_env()

LOW_VIEWS = int(os.environ.get("LOW_VIEWS", "500"))
LOW_AGE_DAYS = float(os.environ.get("LOW_AGE_DAYS", "7"))
MAX_PAGES = 40  # 40 x 50 = 2000 media, far above this account's size

FEED_METRICS = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions"]
REEL_METRICS = FEED_METRICS + ["ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]
RATES = ["like_rate", "comment_rate", "share_rate", "save_rate", "engagement_rate"]  # % of reach
COLUMNS = (["media_id", "name", "kind", "type", "posted_at_ist", "weekday", "hour_ist", "age_days",
            "permalink"] + FEED_METRICS + ["avg_watch_s", "total_watch_min"] + RATES +
           ["hook", "hashtags", "caption"])
IN_ACTIONS = bool(os.environ.get("GITHUB_ACTIONS"))

# WhatsApp template parameters: no newlines/tabs, and the whole body must stay under 1024 chars
PARAM_BUDGET = {"latest": 220, "low": 400}


class ApiError(Exception):
    pass


def check(resp):
    if not resp.ok:
        raise ApiError(f"API error {resp.status_code}: {resp.text}")
    return resp.json()


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def list_media(ig_user, token, ver):
    url = f"https://graph.facebook.com/{ver}/{ig_user}/media"
    params = {"fields": "id,caption,media_type,media_product_type,permalink,timestamp,"
                        "like_count,comments_count", "limit": 50, "access_token": token}
    out = []
    for _ in range(MAX_PAGES):
        page = check(requests.get(url, params=params, timeout=30))
        out += page.get("data", [])
        url, params = page.get("paging", {}).get("next"), None
        if not url:
            break
    return out


def metric_value(item):
    if "total_value" in item:
        return item["total_value"].get("value")
    vals = item.get("values") or [{}]
    return vals[0].get("value")


def insights(media, token, ver):
    """Lifetime insights of one media as {metric: value}. Falls back to like/comment counts
    when Meta has no insights for it (e.g. posted before the account went professional)."""
    reel = media.get("media_product_type") == "REELS"
    metrics = REEL_METRICS if reel else FEED_METRICS
    try:
        data = check(requests.get(f"https://graph.facebook.com/{ver}/{media['id']}/insights",
                                  params={"metric": ",".join(metrics), "access_token": token},
                                  timeout=30)).get("data", [])
        return {d["name"]: metric_value(d) for d in data}
    except (ApiError, requests.RequestException) as e:
        print(f"WARNING: no insights for {media['id']}: {e}")
        return {"likes": media.get("like_count"), "comments": media.get("comments_count")}


def names_by_media_id():
    names = {}
    for kind, path in STATE_FILES.items():
        for e in load(path, []):
            if e.get("media_id"):
                names[e["media_id"]] = (e["id"], kind)
    return names


def pct(part, whole):
    ok = isinstance(part, (int, float)) and isinstance(whole, (int, float)) and whole > 0
    return round(100 * part / whole, 2) if ok else None


def build_rows(media_list, token, ver):
    names = names_by_media_id()
    now = datetime.now(timezone.utc)
    rows = []
    for m in media_list:
        ins = insights(m, token, ver)
        posted = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        local = posted.astimezone(IST)
        name, kind = names.get(m["id"], (None, None))
        watch_ms = ins.get("ig_reels_avg_watch_time")
        total_ms = ins.get("ig_reels_video_view_total_time")
        caption = m.get("caption") or ""
        reach = ins.get("reach")
        rows.append({
            "media_id": m["id"],
            "name": name or "",
            "kind": kind or "",
            "type": m.get("media_product_type") or m.get("media_type", ""),
            "posted": posted,
            "posted_at_ist": local.strftime("%Y-%m-%d %H:%M"),
            "weekday": local.strftime("%a"),
            "hour_ist": local.hour,
            "age_days": round((now - posted).total_seconds() / 86400, 1),
            "permalink": m.get("permalink", ""),
            **{k: ins.get(k) for k in FEED_METRICS},
            "avg_watch_s": round(watch_ms / 1000, 1) if isinstance(watch_ms, (int, float)) else None,
            "total_watch_min": round(total_ms / 60000, 1) if isinstance(total_ms, (int, float)) else None,
            "like_rate": pct(ins.get("likes"), reach),
            "comment_rate": pct(ins.get("comments"), reach),
            "share_rate": pct(ins.get("shares"), reach),
            "save_rate": pct(ins.get("saved"), reach),
            "engagement_rate": pct(ins.get("total_interactions"), reach),
            "hook": caption.split("\n")[0][:150],
            "hashtags": " ".join(re.findall(r"#\w+", caption)),
            "caption": clean(caption),
        })
    return rows


def write_csv(rows):
    CSV_DIR.mkdir(exist_ok=True)
    dated = CSV_DIR / f"insights_{datetime.now(IST):%Y-%m-%d}.csv"
    for path in (dated, CSV_DIR / "latest.csv"):
        # utf-8-sig so Excel shows emoji and Hindi text correctly
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: ("" if r.get(k) is None else r[k]) for k in COLUMNS})
    print(f"wrote {CSV_DIR.name}/{dated.name} and {CSV_DIR.name}/latest.csv ({len(rows)} posts)")


def label(r):
    if r["name"]:
        return f"{r['kind'].capitalize()} {r['name']}"
    kind = "Reel" if r["type"] == "REELS" else "Post"
    return f"{kind} of {r['posted'].astimezone(IST):%d %b}"


def num(v):
    return f"{v:,}" if isinstance(v, int) else "?"


def clean(text):
    """WhatsApp rejects newlines, tabs and 4+ spaces in template parameters."""
    return re.sub(r"\s{2,}", " ", text.replace("\n", " ").replace("\t", " ")).strip()


def fit(parts, budget, sep=" | "):
    """Join as many parts as fit in budget chars, keeping room for a '+N more' note.
    Returns (text, number of parts used)."""
    reserve = len(f"{sep}+999 more in the next report")
    used = []
    for i, p in enumerate(parts):
        room = budget if i == len(parts) - 1 else budget - reserve
        if len(sep.join(used + [p])) > room:
            break
        used.append(p)
    text = sep.join(used)
    if len(used) < len(parts):
        text += f"{sep if used else ''}+{len(parts) - len(used)} more in the next report"
    return text, len(used)


def build_message(rows, reported, now):
    # posts from yesterday: published 12-36h ago, so their first day of numbers is in
    latest = [r for r in rows if timedelta(hours=12) <= now - r["posted"] <= timedelta(hours=36)]
    latest_parts = [f"{label(r)}, {num(r['views'])} views, {num(r['likes'])} likes, "
                    f"{num(r['saved'])} saves, {num(r['shares'])} shares {r['permalink']}"
                    for r in latest]
    p2 = fit(latest_parts, PARAM_BUDGET["latest"])[0] if latest_parts else "No posts in the last day"

    week = [r for r in rows if now - r["posted"] <= timedelta(days=7)]
    tot = lambda k: sum(r[k] for r in week if isinstance(r[k], int))
    watch = [r["avg_watch_s"] for r in week if r["avg_watch_s"] is not None]
    p3 = (f"{len(week)} posts, {tot('views'):,} views, {tot('likes'):,} likes, "
          f"{tot('saved'):,} saves, {tot('shares'):,} shares")
    if watch:
        p3 += f", average watch {sum(watch) / len(watch):.1f}s"

    low = [r for r in rows if r["type"] == "REELS" and r["media_id"] not in reported
           and isinstance(r["views"], int) and r["views"] < LOW_VIEWS
           and now - r["posted"] >= timedelta(days=LOW_AGE_DAYS)]
    low.sort(key=lambda r: r["posted"])
    low_parts = [f"{label(r)}, {r['views']} views {r['permalink']}" for r in low]
    p4, used = fit(low_parts, PARAM_BUDGET["low"]) if low_parts else ("None today", 0)

    params = [now.astimezone(IST).strftime("%d %b %Y"), p2, p3, p4]
    return [clean(p) for p in params], [r["media_id"] for r in low[:used]]


def send_whatsapp(params, ver):
    env = {k: os.environ.get(k, "") for k in
           ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_TO")}
    missing = [k for k, v in env.items() if not v]
    if missing:
        raise ApiError(f"WhatsApp not sent, missing env: {', '.join(missing)}")
    body = {
        "messaging_product": "whatsapp",
        "to": env["WHATSAPP_TO"],
        "type": "template",
        "template": {
            "name": os.environ.get("WHATSAPP_TEMPLATE", "daily_report"),
            "language": {"code": os.environ.get("WHATSAPP_LANG", "en")},
            "components": [{"type": "body",
                            "parameters": [{"type": "text", "text": p} for p in params]}],
        },
    }
    res = check(requests.post(
        f"https://graph.facebook.com/{ver}/{env['WHATSAPP_PHONE_NUMBER_ID']}/messages",
        headers={"Authorization": f"Bearer {env['WHATSAPP_TOKEN']}"}, json=body, timeout=30))
    print(f"WhatsApp accepted: {res.get('messages', [{}])[0].get('id')}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="build the message, send nothing")
    ap.add_argument("--csv-only", action="store_true", help="write insights/*.csv, no message")
    args = ap.parse_args()
    if args.csv_only and IN_ACTIONS:
        sys.exit("--csv-only is for local runs: the repo is public, keep the CSV off GitHub")

    ig_user, token = os.environ.get("IG_USER_ID", ""), os.environ.get("IG_ACCESS_TOKEN", "")
    if not ig_user or not token:
        sys.exit("missing env: IG_USER_ID, IG_ACCESS_TOKEN")
    ver = os.environ.get("GRAPH_API_VERSION", "v23.0")

    rows = build_rows(list_media(ig_user, token, ver), token, ver)
    if args.csv_only:
        write_csv(rows)
        return

    reported = load(REPORTED, [])
    params, flagged = build_message(rows, set(reported), datetime.now(timezone.utc))
    # Actions logs of a public repo are public: print the numbers only on a local run
    if IN_ACTIONS:
        print(f"message built: {len(rows)} posts read, {len(flagged)} low-view reels to flag")
    else:
        for i, p in enumerate(params, 1):
            print(f"{{{{{i}}}}} {p}")
    if args.dry_run:
        print("DRY RUN: nothing sent")
        return

    send_whatsapp(params, ver)
    if flagged:
        REPORTED.write_text(json.dumps(reported + flagged, indent=2) + "\n", encoding="utf-8")
        print(f"flagged {len(flagged)} low-view reels")


if __name__ == "__main__":
    try:
        main()
    except ApiError as e:
        sys.exit(str(e))
