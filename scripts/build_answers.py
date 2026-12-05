#!/usr/bin/env python3
"""
Build reply_answers.json (gitignored) from the local answer files, for the comment reply bot.

Sources (all local, never committed):
  cupnotic_reels/captions_and_answers.txt         puzzle reels      "Answer: 2 & 4"
  cupnotic_reels/trial_captions_and_answers.txt   trial reels
  new_formats/out/captions_and_answers.txt        race/survive      "race_vibes   GAMER > STUDY"
  new_formats/out/reply_aliases.json             extra spellings for race/survive picks
  MERGE_FINALS below                              merge reels (final form; public in merge_reel.py anyway)

Entries already in reply_answers.json keep any hand edits (extra aliases etc.); only new ids are added.

  python scripts/build_answers.py          # write reply_answers.json
  python scripts/build_answers.py --push   # write it, then store it as the REPLY_ANSWERS repo secret
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "reply_answers.json"
PUZZLE_FILES = [ROOT / "cupnotic_reels" / "captions_and_answers.txt",
                ROOT / "cupnotic_reels" / "trial_captions_and_answers.txt"]
MIDDAY_FILE = ROOT / "new_formats" / "out" / "captions_and_answers.txt"
HEADER = re.compile(r"^.+\(\s*([\w\-]+)\.mp4\s*\)\s*$")

# merge theme -> words/emoji that count as the final form (last emoji of the theme in merge_reel.py)
MERGE_FINALS = {
    "animals": ["🦕", "dinosaur", "dino", "brontosaurus", "sauropod"],
    "vehicles": ["🛸", "ufo", "flying saucer", "spaceship", "alien ship"],
    "space": ["👽", "alien"],
    "fruits": ["🍕", "pizza"],
    "ocean": ["🧜", "mermaid", "merman"],
    "evolution": ["🤖", "robot", "ai", "cyborg"],
    "buildings": ["🗿", "moai", "statue", "easter island"],
    "egg": ["🍗", "chicken leg", "drumstick", "leg piece", "chicken", "fried chicken"],
    "riches": ["💸", "flying money", "money flying", "broke", "money gone"],
    "desserts": ["🦷", "tooth", "teeth", "cavity", "dentist"],
    "school": ["🏝", "island", "beach", "vacation", "holiday", "retirement", "retire"],
    "tech": ["🧠", "brain"],
    "bugs": ["🐉", "dragon"],
    "fire": ["🌌", "galaxy", "universe", "milky way", "cosmos"],
}


# extra spellings for race/survive picks (local, gitignored: it names the finalists)
ALIASES_FILE = ROOT / "new_formats" / "out" / "reply_aliases.json"
ALIASES = json.loads(ALIASES_FILE.read_text(encoding="utf-8")) if ALIASES_FILE.exists() else {}


def with_aliases(terms):
    return terms + [a for t in terms for a in ALIASES.get(t, [])]


def puzzle_answers():
    out = {}
    for path in PUZZLE_FILES:
        if not path.exists():
            print(f"skip: no {path.relative_to(ROOT)}")
            continue
        current = None
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            m = HEADER.match(line)
            if m:
                current = m.group(1)
            elif current and line.lower().startswith("answer:"):
                value = re.sub(r"\(.*?\)", "", line.split(":", 1)[1])  # drop notes like "(dice 4)"
                parts = [p.strip().lower() for p in value.split("&") if p.strip()]
                out[current] = {"kind": "puzzle", "answer": parts}
    return out


def midday_answers():
    out = {}
    if not MIDDAY_FILE.exists():
        print(f"skip: no {MIDDAY_FILE.relative_to(ROOT)}")
        return out
    for raw in MIDDAY_FILE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^((?:race|survive)_\w+)\s*>?\s+(.+?)\s*>\s*(.+)$", raw.strip())
        if m:
            rid, win, second = m.groups()
            out[rid] = {"kind": rid.split("_")[0], "win": with_aliases([win.strip().lower()]),
                        "lose": with_aliases([second.strip().lower()])}
    return out


def merge_answers():
    out = {}
    for m in json.loads((ROOT / "merges.json").read_text(encoding="utf-8")):
        theme = m["id"].split("_", 2)[2]
        if theme in MERGE_FINALS:
            out[m["id"]] = {"kind": "merge", "win": MERGE_FINALS[theme]}
        else:
            print(f"WARNING: no final form for {m['id']}; add it to MERGE_FINALS")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="store as the REPLY_ANSWERS GitHub secret")
    args = ap.parse_args()

    built = {**puzzle_answers(), **midday_answers(), **merge_answers()}
    existing = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    merged = {**built, **existing}  # hand edits win
    OUT.write_text(json.dumps(merged, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kinds = {}
    for v in merged.values():
        kinds[v["kind"]] = kinds.get(v["kind"], 0) + 1
    print(f"wrote {len(merged)} answers to {OUT.name}: {kinds}")

    if args.push:
        body = json.dumps(merged, separators=(",", ":"), ensure_ascii=False)
        r = subprocess.run(["gh", "secret", "set", "REPLY_ANSWERS"], input=body.encode("utf-8"), cwd=ROOT)
        if r.returncode:
            sys.exit("gh secret set failed")
        print("REPLY_ANSWERS secret updated")


if __name__ == "__main__":
    main()
