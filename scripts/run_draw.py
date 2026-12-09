#!/usr/bin/env python3
"""
One-step daily lucky draw, run on this PC between the entry cutoff (~6:18 PM IST) and the 7:17 PM post:

  1. git pull, so posted.json knows the latest reel
  2. get who follows: paste the list from Zorcha's "Followers (draw)" segment when asked
     (Export Audience is paid; a recent export CSV in Downloads is still used if there is one)
  3. run the draw on the latest daily reel (scripts/draw.py pick)
  4. render the clip (names partly hidden) and put it in front of the next queued reel
  5. commit + push that reel, so the 7:17 PM post carries the draw
  6. show a Windows notification and print what is left to do (pay, move Zorcha to the new reel)

The untouched next reel is kept in draws/originals/, so running again (say with --skip) re-merges
from the original instead of stacking two clips. Usernames stay on this PC: draws/ and zorcha*.csv
are gitignored, the commit holds only the merged video, whose clip shows hidden names.

  python scripts/run_draw.py                        # the normal daily run (or double-click run_draw.bat)
  python scripts/run_draw.py --followers PATH.csv   # use this export instead of searching for one
  python scripts/run_draw.py --skip someuser        # leave someone out and draw again
  python scripts/run_draw.py --show-name            # winner's full name in the clip, only with their OK
  python scripts/run_draw.py --no-push              # merge locally, commit nothing
  python scripts/run_draw.py --test --reel gold_rush_307   # dry run on an old reel: output to
                                                           # new_formats/out/sim/, record deleted after
"""
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import draw  # noqa: E402  (loads .env)

ROOT = draw.ROOT
DRAWS = draw.DRAWS
ORIGINALS = DRAWS / "originals"
SIM = ROOT / "new_formats" / "out" / "sim"
IST = timezone(timedelta(hours=5, minutes=30))
POST_UTC = (13, 47)          # daily-reel.yml TARGET_UTC
CUTOFF_HOURS = 23.0
EXPORT_MAX_AGE_H = 6
# Zorcha Audience, saved segment "Followers (draw)" = filter "Follows you" (free plan; Export needs a paid plan)
FOLLOWERS_URL = ("https://zorcha.com/app/6b19215401bee29f439bd6d5/audience"
                 "?segment_id=9b45bb9e-fd22-463e-9419-0d15b6b6c662")


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"git {' '.join(args)} failed:\n{r.stderr.strip() or r.stdout.strip()}")
    return r


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def is_zorcha_export(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            header = next(csv.reader(f), [])
    except (OSError, UnicodeDecodeError):
        return False
    return any(h.strip().lower() == "following you" for h in header)


def parse_handles(text):
    """Usernames from text copied off Zorcha's Audience page (or one name per line).
    If any @handle is present only those count, so menu text copied along is ignored."""
    tagged = re.findall(r"@([A-Za-z0-9._]{1,30})", text)
    names = tagged or [w for line in text.splitlines() for w in [line.strip().lstrip("@")]
                       if re.fullmatch(r"[A-Za-z0-9._]{1,30}", w)]
    return sorted({n.lower() for n in names} - {"cupnotic"})


def followers_csv(names):
    """Write names as a Zorcha-style CSV (gitignored draws/) for draw.py --followers."""
    DRAWS.mkdir(exist_ok=True)
    path = DRAWS / f"followers_{datetime.now(IST):%Y-%m-%d}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Username", "Following you"])
        w.writerows([n, "Yes"] for n in names)
    return path


def paste_followers():
    print(f"\nOpen Zorcha's follower list:\n  {FOLLOWERS_URL}\n"
          "Press Ctrl+A then Ctrl+C on that page, right-click here to paste, then press Enter on an empty line\n"
          "(or Ctrl+Z then Enter). An empty list means nobody who answered follows.\n")
    lines = []
    for line in sys.stdin:
        if not line.strip() and lines:
            break
        lines.append(line)
    names = parse_handles("".join(lines))
    print(f"{len(names)} followers read" + (f": {', '.join('@' + n for n in names[:8])}"
                                            + (" ..." if len(names) > 8 else "") if names else ""))
    if not names and input("No followers pasted: draw with no eligible entries? [y/N] ").strip().lower() != "y":
        sys.exit("stopped: run again and paste the list")
    return followers_csv(names)


def find_export(given):
    """Follower list: --followers (Zorcha CSV export or pasted text), a recent CSV export
    (paid Zorcha plan), or else paste it from the "Followers (draw)" segment."""
    if given:
        p = Path(given)
        if not p.exists():
            sys.exit(f"{p} not found")
        return p if is_zorcha_export(p) else followers_csv(parse_handles(p.read_text(encoding="utf-8")))
    newest = time.time() - EXPORT_MAX_AGE_H * 3600
    found = [p for d in (Path.home() / "Downloads", ROOT) for p in d.glob("*.csv")
             if p.stat().st_mtime >= newest and is_zorcha_export(p)]
    return max(found, key=lambda p: p.stat().st_mtime) if found else paste_followers()


def notify(title, text):
    """Windows toast; falls back to nothing (the summary is printed anyway)."""
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "''")
    ps = f"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml('<toast><visual><binding template="ToastGeneric"><text>{esc(title)}</text><text>{esc(text)}</text></binding></visual></toast>')
$app = '{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)


def main():
    ap = argparse.ArgumentParser(description="daily lucky draw: draw, clip, merge, push")
    ap.add_argument("--followers", help="Zorcha Audience export (default: newest one found)")
    ap.add_argument("--skip", nargs="*", default=[], help="usernames to leave out (forces a new draw)")
    ap.add_argument("--show-name", action="store_true", help="winner's full name in the clip (only with their OK)")
    ap.add_argument("--redo", action="store_true", help="draw again even if today's record exists")
    ap.add_argument("--no-push", action="store_true", help="merge locally, do not commit or push")
    ap.add_argument("--test", action="store_true", help="dry run: output to new_formats/out/sim, record removed")
    ap.add_argument("--reel", help="draw reel id (default: latest daily reel); with --test, any old reel")
    ap.add_argument("--prize", type=int, default=20)
    a = ap.parse_args()
    now = datetime.now(timezone.utc)

    # 1. latest posting state
    if not a.test:
        git("pull", "--ff-only", "-q")
    posted, queue = load("posted.json"), load("posts.json")
    reel = next((p for p in posted if p["id"] == a.reel), None) if a.reel else draw.latest_daily()
    if not reel or not reel.get("media_id"):
        sys.exit(f"reel {a.reel} not found in posted.json")
    cutoff = datetime.fromisoformat(reel["posted_at"]) + timedelta(hours=CUTOFF_HOURS)
    if now < cutoff and not a.test:
        sys.exit(f"Entries for {reel['id']} are open until {cutoff.astimezone(IST):%H:%M} IST. Run after that.")
    done = {p["id"] for p in posted}
    nxt = next((p for p in queue if p["id"] not in done), None) or sys.exit("posts.json has no unposted reel")
    post_at = now.replace(hour=POST_UTC[0], minute=POST_UTC[1], second=0, microsecond=0)
    if not a.test and timedelta(0) < post_at - now < timedelta(minutes=4):
        print(f"WARNING: the post goes out at {post_at.astimezone(IST):%H:%M} IST, only minutes away. "
              "If the push lands late, the plain reel posts without the draw.")

    # 2-3. draw (reuse today's record unless asked to draw again)
    print(f"draw reel  {reel['id']}\nnext reel  {nxt['id']}")
    old = sorted(f for f in DRAWS.glob(f"*_{reel['id']}.json") if not f.name.startswith("demo")) if DRAWS.exists() else []
    if old and a.test:
        sys.exit(f"{old[-1].name} is a real draw record: --test would overwrite it. Pick another --reel.")
    if old and not (a.redo or a.skip or a.test):
        rec_path = old[-1]
        print(f"using existing draw {rec_path.name} (--redo to draw again)")
    else:
        for f in old:
            if not a.test:
                f.unlink()  # one record per reel, so "previous winner" stays right
        export = find_export(a.followers)  # asked only when drawing anew
        print(f"followers  {export}")
        rec_path = draw.pick(argparse.Namespace(reel=reel["id"], prize=a.prize, cutoff_hours=CUTOFF_HOURS,
                                                followers=str(export), skip=a.skip))
    rec = json.loads(rec_path.read_text(encoding="utf-8"))

    # 4. clip + merge, always from the untouched next reel
    args = [sys.executable, str(ROOT / "new_formats" / "fmt_draw.py"), "clip", str(rec_path)]
    out = subprocess.run(args + (["--show-name"] if a.show_name else []), cwd=ROOT,
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"clip failed:\n{out.stderr}")
    clip = Path(out.stdout.strip().splitlines()[-1])
    reel_mp4 = ROOT / nxt["video"]
    if a.test:
        source, target = reel_mp4, SIM / f"run_draw_test_{nxt['id']}.mp4"
    else:
        ORIGINALS.mkdir(parents=True, exist_ok=True)
        source, target = ORIGINALS / reel_mp4.name, reel_mp4
        if not source.exists():
            shutil.copy2(reel_mp4, source)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"_merging_{target.name}")
    merge = subprocess.run([sys.executable, str(ROOT / "new_formats" / "fmt_draw.py"), "merge",
                            str(clip), str(source), str(tmp)], cwd=ROOT, capture_output=True, text=True)
    if merge.returncode:
        sys.exit(f"merge failed:\n{merge.stderr}")
    try:
        tmp.replace(target)
    except PermissionError:
        sys.exit(f"{target} is open in another program (a video player?). Close it and run again.")
    print(f"merged     {target}")

    # 5. commit + push (only the merged video: no usernames)
    pushed = False
    if a.test:
        rec_path.unlink()  # a test draw must not become "yesterday's winner"
        import draw_page  # noqa: E402
        draw_page.build()
    elif not a.no_push:
        rel = target.relative_to(ROOT).as_posix()
        git("add", "--", rel)
        if git("diff", "--cached", "--quiet", check=False).returncode:
            git("commit", "-q", "-m", f"chore: draw clip in front of {nxt['id']} (draw for {reel['id']})")
        for _ in range(3):
            if git("pull", "--rebase", "-q", check=False).returncode == 0 and git("push", "-q", check=False).returncode == 0:
                pushed = True
                break
            time.sleep(5)
        if not pushed:
            sys.exit("push failed: run `git pull --rebase && git push` by hand before 7:17 PM")
    rec["merged_into"] = nxt["id"]
    if rec_path.exists():
        rec_path.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")

    # 6. tell the user
    win = rec.get("winner")
    head = (f"Winner @{win} - pay Rs {rec['prize']}" if win else "No winner today")
    body = (f"{rec.get('correct', 0)} correct, {len(rec['entrants'])} entries. "
            + ("Pushed: the 7:17 PM reel carries the draw." if pushed else "Not pushed." if not a.test else "Test only."))
    print(f"\n{head}\n{body}")
    if not a.test:
        print(f"Still to do: pay by UPI; after the post, move Zorcha's automation to {nxt['id']}.")
        print(f"Draw page: {DRAWS / 'index.html'}")
    notify("Cupnotic draw done", f"{head}. {body}")


if __name__ == "__main__":
    main()
