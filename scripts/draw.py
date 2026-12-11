#!/usr/bin/env python3
"""
Daily lucky draw: everyone whose FIRST comment on a reel has the correct answer (posted before the
cutoff) gets one entry. The winner is fixed by the entrant list itself, so anyone can check it:

    code   = sha256("\\n".join(sorted usernames) + "\\n" + reel id)
    winner = sorted_usernames[int(code, 16) % len]

A winner who does not follow is skipped with --skip; the draw is then rerun without them.
The previous draw's winner is left out automatically, unless they are the only eligible entry.
Draw records hold usernames, so they live in draws/ (gitignored: the repo is public).
Runs locally, never in GitHub Actions.

Env: IG_USER_ID, IG_ACCESS_TOKEN (same token as the reply bot), GRAPH_API_VERSION (default v23.0).
Locally these come from .env (copy .env.example).

  python scripts/draw.py pick                      # latest daily reel, prize 20
  python scripts/draw.py pick --reel gold_rush_307 --prize 20 --cutoff-hours 23
  python scripts/draw.py pick --followers zorcha_audience.csv   # Zorcha export: only "Following you" rows count
  python scripts/draw.py pick --skip someuser      # winner did not follow: draw again without them
  python scripts/draw.py demo                      # fake entrants, to preview the clip
Then render the clip and join it to the next reel:
  python new_formats/fmt_draw.py clip draws/<record>.json            # names partly hidden
  python new_formats/fmt_draw.py clip draws/<record>.json --show-name   # winner in full, only with their OK
  python new_formats/fmt_draw.py merge <clip.mp4> <reel.mp4> <out.mp4>
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Messages carry the rupee sign; a Windows console (cp1252) cannot print it and would crash.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from envfile import load_env  # noqa: E402
from reply_comments import fetch, media_index, verdict  # noqa: E402

load_env()

ROOT = Path(__file__).resolve().parent.parent
DRAWS = ROOT / "draws"
FOLLOWING_YES = {"yes", "true", "1", "y", "following", "✓", "✔", "✅"}


def winner_of(entrants, reel_id):
    names = sorted(entrants)
    code = hashlib.sha256(("\n".join(names) + "\n" + reel_id).encode()).hexdigest()
    return names[int(code, 16) % len(names)], code


def latest_daily():
    posted = json.loads((ROOT / "posted.json").read_text(encoding="utf-8"))
    return [p for p in posted if p.get("media_id")][-1]


def read_followers(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows, header = list(reader), reader.fieldnames or []  # header read even when the export has no rows
    col = next((c for c in header if "user" in c.lower() or "insta" in c.lower()), None)
    if not col:
        sys.exit(f"{path}: no username column found")
    # Zorcha's Audience export has a "Following you" column: keep only people who follow @cupnotic
    fcol = next((c for c in header if c.strip().lower() == "following you"), None)
    if fcol:
        rows = [r for r in rows if (r[fcol] or "").strip().lower() in FOLLOWING_YES]
    return {r[col].strip().lstrip("@").lower() for r in rows if r[col].strip()}


def save(rec):
    DRAWS.mkdir(exist_ok=True)
    path = DRAWS / f"{rec['date']}_{rec['reel']}.json"
    path.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"winner: @{rec['winner']}  ({len(rec['entrants'])} entrants, code {rec['code'][:8]})" if rec["winner"]
          else f"no winner: {rec.get('correct', 0)} correct, none eligible (prize stays ₹{rec['prize']}, no rollover)")
    print(f"saved {path}")
    import draw_page  # noqa: E402  (local page of all draws, in gitignored draws/)
    print(f"draw page: {draw_page.build()}")
    return path


def previous_winner(reel_id):
    """Winner of the latest real draw for a different reel (demo records ignored), or None."""
    recs = []
    for f in DRAWS.glob("*.json") if DRAWS.exists() else []:
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("date") != "demo" and r.get("reel") != reel_id and r.get("winner"):
            recs.append((r["date"], f.name, r["winner"]))
    return max(recs)[2] if recs else None


def pick(a):
    rec_reel = next((p for p in json.loads((ROOT / "posted.json").read_text(encoding="utf-8"))
                     if p["id"] == a.reel), None) if a.reel else latest_daily()
    if not rec_reel or not rec_reel.get("media_id"):
        sys.exit(f"reel {a.reel} not found in posted.json")
    answers = json.loads((ROOT / "reply_answers.json").read_text(encoding="utf-8"))
    answer = answers.get(rec_reel["id"]) or sys.exit(f"no answer for {rec_reel['id']} in reply_answers.json")
    posted_at = datetime.fromisoformat(rec_reel["posted_at"])
    cutoff = posted_at + timedelta(hours=a.cutoff_hours)

    me, media = fetch(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"],
                      os.environ.get("GRAPH_API_VERSION", "v23.0"))
    m = next((m for m in media if m["id"] == rec_reel["media_id"]), None)
    if m is None:
        sys.exit("reel not among the account's recent media")
    comments = sorted(m.get("comments", []), key=lambda c: c["timestamp"])  # fetch() returns a flat list
    first = {}
    for c in comments:
        u = c.get("username", "").lower()
        when = datetime.strptime(c["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        if u and u != me.lower() and u not in first and when <= cutoff:
            first[u] = c
    correct = sorted(u for u, c in first.items() if verdict(answer, c.get("text", "")) == "correct")
    n_correct = len(correct)
    if a.followers:
        fol = read_followers(a.followers)
        not_following = [u for u in correct if u not in fol]
        correct = [u for u in correct if u in fol]
    else:
        not_following = []
    skipped = sorted(set(s.lower().lstrip("@") for s in a.skip))
    pool = [u for u in correct if u not in skipped]
    # rule: the previous draw's winner sits this one out, unless they are the only eligible entry
    prev = previous_winner(rec_reel["id"])
    held_out = prev if prev in pool and len(pool) > 1 else None
    if held_out:
        pool.remove(held_out)
        print(f"previous winner @{held_out} left out (other entries exist)")
    winner, code = winner_of(pool, rec_reel["id"]) if pool else (None, None)
    return save(dict(date=datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d"), reel=rec_reel["id"],
              prize=a.prize, cutoff=cutoff.isoformat(), commenters=len(first), correct=n_correct, entrants=pool,
              skipped=skipped, not_following=not_following, previous_winner_left_out=held_out, winner=winner, code=code))


def demo(a):
    names = ["chai.and.code", "riya_sharma21", "the_puzzle_guy", "meera.k", "arjun_plays", "sneha__", "vikas.3d",
             "pixel_pooja", "rahul.nair", "cupcake_kavya", "dev_on_duty", "ananya.draws"]
    w, code = winner_of(names, "demo_reel")
    save(dict(date="demo", reel="demo_reel", prize=a.prize, cutoff=None, commenters=19, correct=len(names), entrants=sorted(names),
              skipped=[], not_following=[], winner=w, code=code))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pick", "demo"])
    ap.add_argument("--reel", help="reel id from posted.json (default: latest daily reel)")
    ap.add_argument("--prize", type=int, default=20)
    ap.add_argument("--cutoff-hours", type=float, default=23.0, help="entries close this long after posting")
    ap.add_argument("--followers", help="Zorcha Audience export (CSV); rows not marked \"Following you\" are dropped")
    ap.add_argument("--skip", nargs="*", default=[], help="usernames to leave out (did not follow)")
    a = ap.parse_args()
    {"pick": pick, "demo": demo}[a.cmd](a)
