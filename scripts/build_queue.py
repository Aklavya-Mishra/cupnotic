#!/usr/bin/env python3
"""
Build the posting queues from the (gitignored) caption + answer files:
  cupnotic_reels/captions_and_answers.txt        -> posts.json   (daily reels, state in posted.json)
  cupnotic_reels/trial_captions_and_answers.txt  -> trials.json  (trial reels, state in posted_trials.json)

The "Answer:" lines are dropped so answers never reach the public caption or the repo.
Queue order = the number at the end of each filename (strike_zone_100, golden_egg_201, ...).
Edit posts.json afterwards to reorder or tweak captions.

  python scripts/build_queue.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REELS = "cupnotic_reels"
QUEUES = [  # (source, queue file, state file)
    ("captions_and_answers.txt", "posts.json", "posted.json"),
    ("trial_captions_and_answers.txt", "trials.json", "posted_trials.json"),
]

HEADER = re.compile(r"^.+\(\s*([\w\-]+)\.mp4\s*\)\s*$")


def parse(text):
    posts, current, lines = [], None, []

    def flush():
        if current:
            caption = "\n".join(lines).strip()
            posts.append({"id": current, "caption": caption})

    for raw in text.splitlines():
        m = HEADER.match(raw.strip())
        if m:
            flush()
            current, lines = m.group(1), []
        elif current and not raw.strip().lower().startswith("answer:"):
            lines.append(raw.rstrip())
    flush()
    return posts


def build(src_name, out_name, state_name):
    src = ROOT / REELS / src_name
    if not src.exists():
        print(f"skip {out_name}: no {src_name}")
        return
    posts = parse(src.read_text(encoding="utf-8"))
    out = ROOT / out_name
    state = ROOT / state_name
    posted = {e["id"] for e in json.loads(state.read_text(encoding="utf-8"))} if state.exists() else set()
    queue = []
    for p in posts:
        video = f"{REELS}/{p['id']}.mp4"
        cover = f"{REELS}/covers/{p['id']}_cover.jpg"
        # posted reels had their media deleted after posting; keep their queue entry as-is
        for f in () if p["id"] in posted else (video, cover):
            if not (ROOT / f).exists():
                sys.exit(f"missing file: {f}")
        if len(p["caption"]) > 2200:
            sys.exit(f"{p['id']}: caption over 2200 chars")
        queue.append({"id": p["id"], "video": video, "cover": cover, "caption": p["caption"]})

    queue.sort(key=lambda q: int(re.search(r"(\d+)$", q["id"]).group(1)))
    out.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(queue)} posts to {out.name}")


def main():
    for q in QUEUES:
        build(*q)


if __name__ == "__main__":
    main()
