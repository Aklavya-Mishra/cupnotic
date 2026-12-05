#!/usr/bin/env python3
"""Write races.json and survives.json (12:30 IST queues: race Tue/Fri, survive Wed/Sat).
Copies each finished render from new_formats/out/ into race_reels/media/ or survive_reels/media/.
Captions never name the winner."""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "new_formats" / "out"
FOLLOW = "Follow @cupnotic for the next one 👀"
RACE_TAGS = "#satisfying #oddlysatisfying #merge #pickone #asmr #Cupnotic"
SURVIVE_TAGS = "#satisfying #oddlysatisfying #simulation #findyours #asmr #Cupnotic"

# (file stem, opening lines), in posting order
RACES = [
    ("race_vibes", "🎮 Gamer, Gym, Study or Music?\n\nPick your side BEFORE it starts. No switching later 😤 Comment your pick 👇"),
    ("race_careers", "🩺 Engineer, Doctor, CA or UPSC?\n\nEvery Indian parent has an opinion. Pick yours before it starts 👇"),
    ("race_plates", "🍗 Veg or Non-Veg?\n\nThe oldest debate in India. Lock in your plate before it starts 👇"),
    ("race_rides", "🚆 Road, Rail, Water or Air?\n\nPick your ride. First one to its final form wins 👇"),
    ("race_money", "💸 Saver, Investor, Spender or Business?\n\nBe honest about your money style 👇"),
    ("race_seasons", "🥶 Summer, Monsoon, Winter or Spring?\n\nPick your season and defend it in the comments 👇"),
    ("race_siblings", "👑 Eldest, Middle, Youngest or Only Child?\n\nWho really rules the house? Pick your side 👇 Tag your sibling 😂"),
    ("race_trips", "🏔️ Beach, Mountains, City or Village?\n\nWhere would you go right now? Pick before it starts 👇"),
    ("race_personality", "🦉 Early Bird, Night Owl, Lazy or Foodie?\n\nBe honest. Pick the one that is you 👇"),
    ("race_subjects", "📐 Maths, Science, English or History?\n\nYour favourite subject vs everyone else's. Pick one 👇"),
    ("race_weekend", "😴 Movies, Party, Sleep or Trip?\n\nHow do you spend your weekend? Pick before it starts 👇"),
    ("race_superpower", "🦸 Flying, Invisible, Super Strength or Time Travel?\n\nYou only get one. Pick your superpower 👇"),
]
SURVIVES = [
    ("survive_countries", "🌍 12 countries. 1 ring. Only one stays inside.\n\nFind your country 👀 Who are you supporting? 👇"),
    ("survive_biryani", "🍛 Chicken, Paneer, Mutton, Hyderabadi... only one biryani survives.\n\nFind your favourite 👀 Comment it 👇"),
    ("survive_cities", "🏙️ Mumbai, Delhi, Bengaluru, Hyderabad... only one city stays inside.\n\nFind your city 👀 Comment where you're from 👇"),
    ("survive_drinks", "☕ Chai or Coffee? Or something else?\n\nFind your drink 👀 Only one survives 👇"),
    ("survive_panipuri", "🤤 Pani Puri, Golgappa, Puchka, Gupchup...\n\nWhat do YOU call it? Find yours and comment 👇"),
    ("survive_states", "🍲 Which state has the best food?\n\nFind your state 👀 Only one stays inside 👇"),
    ("survive_sports", "🏏 Cricket, Football, Chess, Badminton fans... which sport survives?\n\nFind yours 👀 Comment it 👇"),
    ("survive_breakfast", "🍳 Poha, Paratha, Idli, Dosa, Maggi...\n\nWhat's the best breakfast? Find yours 👀👇"),
    ("survive_pets", "🐶 Dog people vs Cat people...\n\nFind your favourite pet 👀 Only one survives 👇"),
    ("survive_zodiac", "♍ Find your zodiac sign 👀\n\nLast one inside is the luckiest sign of 2027. Did yours make it? 👇"),
    ("survive_sweets", "🍮 Gulab Jamun, Rasgulla, Jalebi, Kaju Katli...\n\nWhich Indian sweet survives? Find your favourite 👀👇"),
]


def build(items, folder, tags, out_name, state_name):
    state = ROOT / state_name
    posted = {e["id"] for e in json.loads(state.read_text(encoding="utf-8"))} if state.exists() else set()
    media = ROOT / folder / "media"
    media.mkdir(parents=True, exist_ok=True)
    queue = []
    for stem, text in items:
        for ext in (() if stem in posted else (".mp4", "_cover.jpg")):  # posted media stays deleted
            src, dst = SRC / f"{stem}{ext}", media / f"{stem}{ext}"
            if src.exists():
                shutil.copy2(src, dst)
            elif not dst.exists():
                raise SystemExit(f"missing render: {src}")
        queue.append({"id": stem, "video": f"{folder}/media/{stem}.mp4", "cover": f"{folder}/media/{stem}_cover.jpg",
                      "caption": f"{text}\n\n{FOLLOW}\n\n{tags}"})
    (ROOT / out_name).write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(queue)} posts to {out_name}")


if __name__ == "__main__":
    build(RACES, "race_reels", RACE_TAGS, "races.json", "posted_races.json")
    build(SURVIVES, "survive_reels", SURVIVE_TAGS, "survives.json", "posted_survives.json")
