#!/usr/bin/env python3
"""Write races.json and survives.json (12:30 IST queues: race Tue/Thu, survive Wed/Sat).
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
    ("race_careers", "👩‍⚕️ Engineer, Doctor, Chef or Artist?\n\nPick your career BEFORE it starts. No switching later 😤 Comment your pick 👇"),
    ("race_plates", "🍕 Fruits, Veggies, Junk Food or Sweets?\n\nLock in your plate before it starts 👇 Mummy is watching 👀"),
    ("race_money", "💰 Saver, Investor, Spender or Business?\n\nPick your money style first, then watch 👇"),
    ("race_vibes", "🎮 Gamer, Gym, Study or Music?\n\nWhich one are you? Pick before the race starts 👇"),
    ("race_seasons", "🌧️ Summer, Monsoon, Winter or Spring?\n\nYour favourite season vs the rest. Pick one 👇"),
    ("race_animals", "🦈 Land, Sea, Sky or Jungle?\n\nPick your team and watch it merge to the top 👇"),
    ("race_trips", "🏖️ Beach, Mountains, City or Village?\n\nWhere is your next trip? Pick before it starts 👇"),
    ("race_personality", "🦉 Early Bird, Night Owl, Lazy or Foodie?\n\nBe honest. Pick the one that is you 👇"),
    ("race_rides", "✈️ Road, Rail, Water or Air?\n\nPick your ride. First to its final form wins 👇"),
    ("race_elements", "🔥 Fire, Water, Earth or Air?\n\nPick your element before it starts 👇"),
]
SURVIVES = [
    ("survive_countries", "🌍 12 countries. 1 ring. Only one stays inside.\n\nFind your country before the gap gets it 👀 Who are you supporting? 👇"),
    ("survive_months", "🎂 Find your birth month 👀\n\nLast one inside is the luckiest month of 2027. Did yours survive? 👇"),
    ("survive_letters", "🔤 Find the first letter of your name 👀\n\nLast one inside wins. Comment your letter 👇 Send this to them 😅"),
    ("survive_foods", "🍛 Biryani, Momos, Pani Puri, Pizza... which one survives?\n\nFind your favourite and comment it 👇"),
    ("survive_cities", "🏙️ Mumbai, Delhi, Bengaluru... only one city stays inside.\n\nFind your city 👀 Comment where you're from 👇"),
    ("survive_zodiac", "♏ Find your zodiac sign 👀\n\nLast one inside is the luckiest sign of 2027. Did yours make it? 👇"),
    ("survive_states", "🇮🇳 12 states. 1 ring. Only one survives.\n\nFind your state 👀 Comment where you're from 👇"),
    ("survive_colours", "🎨 Find your favourite colour 👀\n\nLast one inside wins. Did yours survive? 👇"),
    ("survive_dates", "📅 Find your birth date 👀 31 balls, only one stays inside.\n\nComment your date 👇 Tag someone born on the winning day"),
    ("survive_animals", "🐯 Pick your spirit animal 👀\n\nLast one inside wins. Which one are you? 👇"),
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
