#!/usr/bin/env python3
"""
Publish the next unposted reel from posts.json to Instagram, then record it in posted.json.

Flow (Instagram Graph API, Facebook Login flavour):
  1. POST /{ig-user-id}/media  media_type=REELS, upload_type=resumable, caption, cover_url
  2. POST rupload.facebook.com/ig-api-upload/{ver}/{container-id}  (video bytes from disk)
  3. poll GET /{container-id}?fields=status_code until FINISHED
  4. POST /{ig-user-id}/media_publish  creation_id=container-id
  5. POST /{media-id}/comments (first comment); failure only warns

Env:
  IG_USER_ID         Instagram professional account ID
  IG_ACCESS_TOKEN    long-lived token (system user token recommended)
  MEDIA_BASE_URL     public base URL where repo files are reachable (cover_url is built from it)
  GRAPH_API_VERSION  default v23.0

  python scripts/post_instagram.py            # post next reel; once posts.json is used up, the
                                              # midday queues take turns in this same slot
  python scripts/post_instagram.py --dry-run  # show what would be posted
  python scripts/post_instagram.py --verify   # full rehearsal, stops before publish
  python scripts/post_instagram.py --merge    # post next merge reel from merges.json
  python scripts/post_instagram.py --midday   # 12:30 IST slot: merge Mon/Thu, race Tue/Fri, survive Wed/Sat, none Sun
  python scripts/post_instagram.py --midday --day tue --dry-run   # preview another weekday's pick
  python scripts/post_instagram.py --trial    # post next reel from trials.json as an Instagram trial reel

Trial reels are shown to non-followers first. TRIAL_GRADUATION picks what happens next:
  SS_PERFORMANCE (default) = Instagram shares it to followers automatically if it performs well
  MANUAL                   = stays a trial until you share it from the Instagram app
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "posts.json"
STATE = ROOT / "posted.json"
TRIAL_QUEUE = ROOT / "trials.json"
TRIAL_STATE = ROOT / "posted_trials.json"
MERGE_QUEUE = ROOT / "merges.json"
MERGE_STATE = ROOT / "posted_merges.json"
# 12:30 IST slot: one queue per kind, picked by the IST weekday (Mon=0). Sunday has no midday reel.
MIDDAY = {"merge": (MERGE_QUEUE, MERGE_STATE), "race": (ROOT / "races.json", ROOT / "posted_races.json"),
          "survive": (ROOT / "survives.json", ROOT / "posted_survives.json")}
MIDDAY_DAYS = {0: "merge", 1: "race", 2: "survive", 3: "merge", 4: "race", 5: "survive"}
DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
IST = timezone(timedelta(hours=5, minutes=30))

POLL_EVERY_S = 10
POLL_TIMEOUT_S = 15 * 60
# skip the run if the account already posted recently (e.g. a manual post from the app)
MIN_GAP_HOURS = float(os.environ.get("MIN_GAP_HOURS", "12"))
# trial reels only check their own history: at most one trial per this many hours
MIN_TRIAL_GAP_HOURS = float(os.environ.get("MIN_TRIAL_GAP_HOURS", "30"))
# merge reels also only check their own history: at most one a day
MIN_MERGE_GAP_HOURS = float(os.environ.get("MIN_MERGE_GAP_HOURS", "16"))

# first comment posted under each new reel (needs instagram_manage_comments on the token)
PUZZLE_COMMENT = "Comment below your answer, Sharp Eyes! 👇"
MERGE_COMMENT = "What's the final form. Tell in comments below! 👇"
RACE_COMMENT = "Which cup did you pick? Tell in comments below! 👇"
SURVIVE_COMMENT = "Did yours make it? Comment yours below! 👇"
COMMENTS = {"merge": MERGE_COMMENT, "race": RACE_COMMENT, "survive": SURVIVE_COMMENT}


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def next_post(queue_path, state_path):
    queue = load(queue_path, [])
    done = {p["id"] for p in load(state_path, [])}
    return next((p for p in queue if p["id"] not in done), None), len(queue) - len(done)


def next_daily_fallback():
    """Queue kind for the daily slot once posts.json is used up, or None if all are empty.
    The non-empty queue that posted longest ago goes next, so merge, race and survive take turns."""
    waiting = []
    for kind, (queue_path, state_path) in MIDDAY.items():
        if next_post(queue_path, state_path)[0]:
            state = load(state_path, [])
            waiting.append((state[-1]["posted_at"] if state else "", kind))
    return min(waiting)[1] if waiting else None


UPLOAD_ATTEMPTS = 3


class ApiError(Exception):
    pass


def check(resp):
    if not resp.ok:
        raise ApiError(f"API error {resp.status_code}: {resp.text}")
    return resp.json()


def hours_since_last_post(ig_user, token, ver):
    """Hours since the newest regular post on the account (any source, incl. manual), or None.
    Trial reels and reels from the 12:30 slot are ignored, so they never block the daily reel.
    Midday reels posted in the daily slot do count: they are that day's daily reel."""
    states = [TRIAL_STATE] + [st for _, st in MIDDAY.values()]
    ignored = {e.get("media_id") for path in states for e in load(path, [])
               if e.get("slot") != "daily"}
    data = check(requests.get(f"https://graph.facebook.com/{ver}/{ig_user}/media", params={
        "fields": "id,timestamp", "limit": 25, "access_token": token}, timeout=30)).get("data", [])
    data = [d for d in data if d["id"] not in ignored]
    if not data:
        return None
    last = datetime.strptime(data[0]["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
    return (datetime.now(timezone.utc) - last).total_seconds() / 3600


def hours_since_recorded(state_path):
    state = load(state_path, [])
    if not state:
        return None
    last = datetime.fromisoformat(state[-1]["posted_at"])
    return (datetime.now(timezone.utc) - last).total_seconds() / 3600


def prepare_container(post, ig_user, token, ver, base_url, trial=None):
    """Create container, upload video, wait until FINISHED. Returns container id.
    trial: None for a normal reel, or a graduation strategy (SS_PERFORMANCE / MANUAL) for a trial reel."""
    graph = f"https://graph.facebook.com/{ver}"
    video = ROOT / post["video"]
    cover_url = base_url.rstrip("/") + "/" + post["cover"]

    # 1. create container
    params = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": post["caption"],
        "cover_url": cover_url,
        "access_token": token,
    }
    if trial:
        params["trial_params"] = json.dumps({"graduation_strategy": trial})
    else:
        params["share_to_feed"] = "true"
    container = check(requests.post(f"{graph}/{ig_user}/media", data=params, timeout=60))["id"]
    print(f"container {container}")

    # 2. upload video bytes
    size = video.stat().st_size
    with video.open("rb") as f:
        up = requests.post(
            f"https://rupload.facebook.com/ig-api-upload/{ver}/{container}",
            headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)},
            data=f, timeout=300)
    check(up)
    print(f"uploaded {video.name} ({size} bytes)")

    # 3. wait for processing
    deadline = time.time() + POLL_TIMEOUT_S
    while True:
        st = check(requests.get(f"{graph}/{container}", params={
            "fields": "status_code,status", "access_token": token}, timeout=30))
        code = st.get("status_code")
        print(f"status {code}")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise ApiError(f"processing failed: {st}")
        if time.time() > deadline:
            raise ApiError("processing timed out")
        time.sleep(POLL_EVERY_S)
    return container


def publish(post, ig_user, token, ver, base_url, verify=False, trial=None):
    graph = f"https://graph.facebook.com/{ver}"

    if verify:
        acct = check(requests.get(f"{graph}/{ig_user}", params={
            "fields": "username", "access_token": token}, timeout=30))
        limit = check(requests.get(f"{graph}/{ig_user}/content_publishing_limit", params={
            "fields": "quota_usage,config", "access_token": token}, timeout=30))
        print(f"account @{acct.get('username')} publishing quota {limit.get('data')}")

    # steps 1-3 retry with a fresh container: Meta's upload endpoint fails transiently
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        try:
            container = prepare_container(post, ig_user, token, ver, base_url, trial)
            break
        except (ApiError, requests.RequestException) as e:
            print(f"attempt {attempt}/{UPLOAD_ATTEMPTS} failed: {e}")
            if attempt == UPLOAD_ATTEMPTS:
                raise ApiError(f"upload failed after {UPLOAD_ATTEMPTS} attempts")
            time.sleep(30)

    if verify:
        print(f"VERIFY OK: container {container} ready, NOT published (expires in 24h)")
        return None, None

    # 4. publish
    media_id = check(requests.post(f"{graph}/{ig_user}/media_publish", data={
        "creation_id": container, "access_token": token}, timeout=60))["id"]
    # already live: a failed permalink lookup must not stop posted.json from being saved
    try:
        link = check(requests.get(f"{graph}/{media_id}", params={
            "fields": "permalink", "access_token": token}, timeout=30)).get("permalink")
    except (ApiError, requests.RequestException):
        link = None
    print(f"published {media_id} {link}")
    return media_id, link


def engage(media_id, ig_user, token, ver, comment):
    """Post the first comment from the account itself (the API cannot like media).
    The reel is already live, so a failure here only prints a warning."""
    graph = f"https://graph.facebook.com/{ver}"
    try:
        cid = check(requests.post(f"{graph}/{media_id}/comments", data={
            "message": comment, "access_token": token}, timeout=30))["id"]
        print(f"first comment {cid}")
    except Exception as e:  # never block posting
        print(f"WARNING: first comment failed (token needs instagram_manage_comments): {e}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="show next reel, no API calls")
    ap.add_argument("--verify", action="store_true",
                    help="run every API step except media_publish; nothing goes live")
    ap.add_argument("--force", action="store_true",
                    help=f"post even if the account posted within the last {MIN_GAP_HOURS}h")
    ap.add_argument("--trial", action="store_true",
                    help="post the next reel from trials.json as an Instagram trial reel")
    ap.add_argument("--merge", action="store_true", help="post the next reel from merges.json")
    ap.add_argument("--midday", action="store_true",
                    help="12:30 IST slot: pick merge/race/survive queue by IST weekday, nothing on Sunday")
    ap.add_argument("--day", choices=DAY_NAMES, help="with --midday: use this weekday instead of today (IST)")
    args = ap.parse_args()
    if sum([args.trial, args.merge, args.midday]) > 1:
        sys.exit("use only one of --trial, --merge, --midday")
    kind = "merge" if args.merge else None
    if args.midday:
        wd = DAY_NAMES.index(args.day) if args.day else datetime.now(IST).weekday()
        kind = MIDDAY_DAYS.get(wd)
        if not kind:
            print(f"{DAY_NAMES[wd]}: no midday reel on this day")
            return
        print(f"{DAY_NAMES[wd]}: midday slot posts a {kind} reel")
    queue_path, state_path = ((TRIAL_QUEUE, TRIAL_STATE) if args.trial else
                              MIDDAY[kind] if kind else (QUEUE, STATE))
    trial = os.environ.get("TRIAL_GRADUATION", "SS_PERFORMANCE").upper() if args.trial else None
    if trial not in (None, "SS_PERFORMANCE", "MANUAL"):
        sys.exit(f"TRIAL_GRADUATION must be SS_PERFORMANCE or MANUAL, got {trial}")

    post, remaining = next_post(queue_path, state_path)
    daily_fallback = False
    if not post and not kind and not args.trial:
        kind = next_daily_fallback()
        if kind:
            daily_fallback = True
            queue_path, state_path = MIDDAY[kind]
            post, remaining = next_post(queue_path, state_path)
            print(f"daily queue empty: posting a {kind} reel in the daily slot")
    if not post and kind:
        print(f"{kind} queue empty: nothing to post")
        return
    if not post:
        sys.exit("queue empty: add reels and rerun scripts/build_queue.py")
    print(f"next{' TRIAL (' + trial + ')' if trial else ''}: {post['id']} ({remaining} left incl. this one)")

    if args.dry_run:
        print(json.dumps(post, indent=2, ensure_ascii=False))
        return

    env = {k: os.environ.get(k, "") for k in ("IG_USER_ID", "IG_ACCESS_TOKEN", "MEDIA_BASE_URL")}
    missing = [k for k, v in env.items() if not v]
    if missing:
        sys.exit(f"missing env: {', '.join(missing)}")

    ver = os.environ.get("GRAPH_API_VERSION", "v23.0")

    if not args.force:
        if trial:
            gap, limit, what = hours_since_recorded(TRIAL_STATE), MIN_TRIAL_GAP_HOURS, "last trial reel"
        elif kind and not daily_fallback:
            # every midday queue counts: one midday reel a day, whatever its kind
            gaps = [g for g in (hours_since_recorded(st) for _, st in MIDDAY.values()) if g is not None]
            gap, limit, what = (min(gaps) if gaps else None), MIN_MERGE_GAP_HOURS, "last midday reel"
        else:
            gap = hours_since_last_post(env["IG_USER_ID"], env["IG_ACCESS_TOKEN"], ver)
            limit, what = MIN_GAP_HOURS, "last post on account"
        print(f"{what}: {'none' if gap is None else f'{gap:.1f}h ago'}")
        if args.verify:
            if gap is not None and gap < limit:
                print("(a real post run would SKIP now)")
        elif gap is not None and gap < limit:
            print(f"SKIP: {what} was {gap:.1f}h ago (< {limit}h). Use --force to override.")
            return

    media_id, link = publish(post, env["IG_USER_ID"], env["IG_ACCESS_TOKEN"], ver,
                             env["MEDIA_BASE_URL"], verify=args.verify, trial=trial)
    if args.verify:
        return

    state = load(state_path, [])
    entry = {"id": post["id"], "media_id": media_id, "permalink": link,
             "posted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if trial:
        entry["trial"] = trial
    if daily_fallback:
        entry["slot"] = "daily"  # makes the 12h gap check count it, so late triggers cannot double post
    state.append(entry)
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    prune_posted(queue_path, state_path)
    # after the record is saved, so a crash here can never cause a double post
    engage(media_id, env["IG_USER_ID"], env["IG_ACCESS_TOKEN"], ver,
           COMMENTS[kind] if kind else PUZZLE_COMMENT)


def prune_posted(queue_path=QUEUE, state_path=STATE):
    """Delete video + cover of every reel in the state file; they are live on Instagram now.
    Instagram already fetched the cover (sha-pinned URL) before publish, so this is safe."""
    queue = {p["id"]: p for p in load(queue_path, [])}
    for entry in load(state_path, []):
        post = queue.get(entry["id"])
        if not post:
            continue
        for rel in (post["video"], post["cover"]):
            f = ROOT / rel
            if f.exists():
                f.unlink()
                print(f"removed {rel}")


if __name__ == "__main__":
    try:
        main()
    except ApiError as e:
        sys.exit(str(e))
