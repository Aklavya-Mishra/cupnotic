#!/usr/bin/env python3
"""
Cupnotic batch 3: built from what the first 14 reels showed.

Daily reels (ids 300+) use only the formats that reached 1.2k-2k views (multi-ball tracking,
blackout, spinning table, fake ending, decoy, golden marked objects). They keep the answer reveal,
because every reel that did well showed it. Each one is a numbered LEVEL that gets a little harder,
and it ends with "Follow for level N+1 tomorrow" to turn viewers into followers.
Dropped: empty-cup mode, 8-hat ring and 12-cup max speed (all stuck under 160 views).

Trial reels (ids 400+) go out as Instagram trial reels (shown to non-followers only), so they test
the formats and ideas that have not been posted yet: split screen, blink grid, wandering orbs,
comment bait, and no-reveal versions of the winners.

  python batch3.py --list
  python batch3.py --out ../batch3_out --part 1/4     # run 1/4..4/4 in parallel
  python batch3.py --out ../batch3_out --export ..    # move rendered files into cupnotic_reels/ and write answer files
"""
import argparse, glob, json, os, re, shutil
import shellgame as sg
from shellgame import T, PRESETS, HASHTAGS
from formats2 import RENDERERS
import batch50

FIRST_LEVEL = 15          # 14 reels are already on the profile
REGULAR_ID, TRIAL_ID = 300, 400
DRAW_LINE = "Right answers enter today's ₹20 draw"  # end-card line on no-reveal daily reels

# base preset, overrides, four titles (one per round), caption line
RECIPES = [
    ("threes_a_crowd", {}, ["TRIPLE THREAT", "CROWD CONTROL", "TRIPLE TROUBLE", "ALL THREE"],
     "🧠 Three balls, one brain. Can you track them ALL? Comment all three cups 👇"),
    ("blackout", {}, ["LIGHTS OUT", "DARK ROOM", "POWER FAILURE", "MIDNIGHT"],
     "💡 The lights keep cutting out. Don't lose the ball in the dark! Which cup? 👇"),
    ("pin_wheel", {}, ["SPIN LANE", "ROLLING PINS", "PIN DIZZY", "LAST LANE"],
     "🎳 One red pin, a spinning lane, zero mercy. Which pin was red? 👇"),
    ("cone_zone", {}, ["DETOUR", "WORK ZONE", "TRAFFIC JAM", "WRONG TURN"],
     "🚧 Think it's over? Think again. Which cone hides the ball at the END? 👇"),
    ("red_herring", {}, ["DECOY", "SILVER SERVICE", "FALSE ALARM", "BAIT AND SWITCH"],
     "🍽️ Two balls, only one matters. Follow GOLD and ignore red. Which dome? 👇"),
    ("double_yolk", {}, ["TWO OF A KIND", "GOLDEN PAIR", "DOUBLE GOLD", "EGG-CELLENT"],
     "🥚🥚 Two golden eggs. Keep track of BOTH. Which numbers? 👇"),
    ("twin_trouble", {}, ["PERFECT PAIR", "SPLIT FOCUS", "TWO BALLS", "DOUBLE TROUBLE"],
     "👀 Two balls at once. Can your brain track both? Comment BOTH cup numbers 👇"),
    ("golden_egg", {}, ["GOLD RUSH", "EGG ROLL", "ONE GOLDEN", "GOLD STANDARD"],
     "🥚 One of these eggs is golden. Keep your eyes on it! Which number? 👇"),
    ("dizzy_table", {}, ["ROUND AND ROUND", "TURNTABLE", "WHIRLPOOL", "SPIN CYCLE"],
     "🌀 The cups shuffle AND the whole table spins. Which cup hides the ball? 👇"),
    ("twin_trouble", dict(blackout=True, title_sub=[("TRACK ", None), ("CYAN", sg.CYAN), (" AND ", None), ("PINK", sg.PINK), (" IN THE DARK", None)]),
     ["DARK TWINS", "BLACKOUT DUO", "NIGHT VISION", "SHADOW PAIR"],
     "🌑 Two balls AND the lights keep dying. Comment both cup numbers 👇"),
    ("threes_a_crowd", dict(rotate=1.0, layout=("ring", 7, 1.20), table=(52, 60, 76),
                            title_sub=[("THREE BALLS ON A ", None), ("SPINNING", sg.GOLD), (" TABLE", None)]),
     ["CAROUSEL", "TRIPLE SPIN", "MERRY MAYHEM", "TORNADO"],
     "🎠 Three balls on a spinning table. Track every one. Comment all three cups 👇"),
    ("spin_doctor", {}, ["SPIN TRAP", "LIME LIGHT", "ROULETTE", "VORTEX"],
     "🌀 Two balls on a spinning table. Only LIME counts. Which cup? 👇"),
    ("night_shift", {}, ["NIGHT ROADS", "STREETLIGHTS", "GRAVEYARD SHIFT", "AFTER DARK"],
     "🌙 Roadworks at night and the power keeps failing. Which cone hides the ball? 👇"),
    ("golden_egg", dict(rotate=1.0, layout=("ring", 7, 1.15), table=(170, 190, 180),
                        title_sub=[("ONE EGG IS ", None), ("GOLD", (214, 150, 20)), (". THE PLATE SPINS", None)]),
     ["EGG SPINNER", "SUNNY SIDE", "SCRAMBLED", "EGG TIMER"],
     "🥚 One golden egg on a spinning plate. Which number? 👇"),
    ("cone_zone", dict(balls=["gold"], title_sub=[("FOLLOW ", None), ("GOLD", sg.GOLD), (". IT'S NOT OVER.", None)], skin="cup",
                       theme=T((40, 60, 96), (6, 9, 18), (230, 232, 240), accent=sg.GOLD)),
     ["FAKE ENDING", "PLOT TWIST", "NOT YET", "OVERTIME"],
     "⏳ It stops... then it doesn't. Which cup hides the ball at the very END? 👇"),
]


def regular_jobs():
    jobs, n = [], len(RECIPES)
    for rnd in range(4):
        for k, (base, over, titles, cap) in enumerate(RECIPES):
            i = rnd * n + k
            level = FIRST_LEVEL + i
            P = dict(PRESETS[base])
            over = dict(over)
            if "title_sub" in over: P["sub"] = over.pop("title_sub")
            if "table" in over: P["theme"] = dict(P["theme"], table=over.pop("table"))
            P.update(over)
            # gentle difficulty ramp: up to 18% faster moves and +3s of shuffling by the last level
            ramp = i / (4 * n - 1)
            a, b = P["speed"]
            P["speed"] = (round(a * (1 - 0.18 * ramp), 3), round(b * (1 - 0.18 * ramp), 3))
            P["shuffle"] = P["shuffle"] + round(3 * ramp)
            P.update(title=titles[rnd], badge_text=f"LEVEL {level}  ·  {{moves}} MOVES", no_reveal=sg.NO_REVEAL,
                     r2=f"Follow for LEVEL {level + 1} tomorrow", r2_nr=DRAW_LINE,
                     caption=f"{cap}\n\nLEVEL {level} 🧩 A new level every day at 7 PM IST, a little harder each time. Follow so you don't miss the next one 👀")
            name = re.sub(r"[^a-z0-9]+", "_", titles[rnd].lower()).strip("_")
            jobs.append(dict(kind="classic", preset=P, name=name, title=titles[rnd], id=f"{name}_{REGULAR_ID + i}"))
    return jobs


def trial_jobs():
    J = {j["title"]: j for j in batch50.jobs()}
    pick = [  # interleaved so consecutive trials test different ideas
        "BRAIN SPLIT", "STARING CONTEST", "TARGET LOCK", "MONTH CHECK", "RED VS BLUE",
        "HALF AND HALF", "GHOST HOUR", "SWARM", "WHICH CITY WINS?", "ROLL THE DICE",
        "TWO AT ONCE", "LIGHTS ON", "FIREFLIES", "CRICKET CRAZY", "KEEP COUNT",
        "MULTITASKER", "STARGAZER", "BUBBLE TROUBLE", "YEAR CHECK", "INDIA'S SHARPEST",
    ]
    jobs = []
    for title in pick:
        j = dict(J[title])
        if j["kind"] == "classic":
            P = dict(PRESETS[j["base"]], title=j["title"], hook=j["hook"])
            jobs.append(dict(kind="classic", preset=P, name=j["name"], title=title))
        else:
            jobs.append(j)
    # no-reveal versions of proven winners: does "comment first" beat showing the answer?
    nr = [("threes_a_crowd", "NO SPOILERS"), ("blackout", "DARK SECRET"), ("pin_wheel", "NO PEEKING"), ("cone_zone", "YOU DECIDE")]
    for pos, (base, title) in zip((4, 10, 16, 22), nr):  # every 6th trial
        P = dict(PRESETS[base], title=title, no_reveal=True,
                 caption=re.sub(r"([?!.])?\s*👇$", lambda m: (m.group(1) or ".") + " No reveal this time: comment your answer FIRST 👇",
                                PRESETS[base]["caption"]))
        jobs.insert(pos, dict(kind="classic", preset=P, name=re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_"), title=title))
    for i, j in enumerate(jobs):
        j["id"] = f"{j['name']}_{TRIAL_ID + i}"
    return jobs


def render(job, out_dir, seed):
    if job["kind"] == "classic":
        key = "b3_" + job["id"]
        PRESETS[key] = job["preset"]
        m = sg.make_video(key, "cupnotic", out_dir, seed)
    else:
        m = RENDERERS[job["kind"]](job, out_dir, seed)
    src = os.path.join(out_dir, m["file"])
    base = os.path.join(out_dir, job["id"])
    shutil.move(src, base + ".mp4")
    shutil.move(src[:-4] + "_cover.jpg", base + "_cover.jpg")
    os.remove(src[:-4] + ".json")
    m.update(file=job["id"] + ".mp4", title=job["title"], kind=job["kind"])
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return m


def export(out_dir, reels_dir):
    """Move rendered reels into cupnotic_reels/ and write the (gitignored) answer + caption files."""
    groups = {"captions_and_answers.txt": [], "trial_captions_and_answers.txt": []}
    for meta_path in sorted(glob.glob(os.path.join(out_dir, "*.json"))):
        m = json.load(open(meta_path, encoding="utf-8"))
        rid = m["file"][:-4]
        num = int(rid.rsplit("_", 1)[1])
        shutil.move(os.path.join(out_dir, rid + ".mp4"), os.path.join(reels_dir, rid + ".mp4"))
        shutil.move(os.path.join(out_dir, rid + "_cover.jpg"), os.path.join(reels_dir, "covers", rid + "_cover.jpg"))
        ans = " & ".join(map(str, m["answer"])) + (f" (dice {m['dice']})" if m.get("dice") else "") \
            + (f" (gold moved {m['gold_moves']}x)" if m.get("gold_moves") else "")
        block = f"{m['title']}  ({rid}.mp4)\nAnswer: {ans}\n{m['caption']}\n"
        groups["trial_captions_and_answers.txt" if num >= TRIAL_ID else "captions_and_answers.txt"].append((num, block))
    for fname, blocks in groups.items():
        path = os.path.join(reels_dir, fname)
        with open(path, "a", encoding="utf-8") as f:
            for _, b in sorted(blocks):
                f.write("\n" + b)
        print(f"{fname}: +{len(blocks)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="1/1"); ap.add_argument("--out", default="batch3_out")
    ap.add_argument("--list", action="store_true"); ap.add_argument("--only", default=None, help="comma list of ids")
    ap.add_argument("--export", default=None, help="cupnotic_reels dir to move finished reels into")
    ap.add_argument("--no-reveal", action="store_true", help="end on 'COMMENT YOUR ANSWER' instead of showing it (lucky draw)")
    a = ap.parse_args()
    sg.NO_REVEAL = a.no_reveal
    J = regular_jobs() + trial_jobs()
    if a.export:
        export(a.out, a.export); raise SystemExit
    if a.list:
        for j in J: print(f"{j['id']:34s} {j['kind']:8s} {j['title']}")
        raise SystemExit
    os.makedirs(a.out, exist_ok=True)
    k, N = map(int, a.part.split("/"))
    sel = [j for i, j in enumerate(J) if i % N == k - 1]
    if a.only: sel = [j for j in J if j["id"] in a.only.split(",")]
    for j in sel:
        num = int(j["id"].rsplit("_", 1)[1])
        m = render(j, a.out, 9000 + num * 7)
        print(f"{m['file']:34s} answer={m['answer']}", flush=True)
