#!/usr/bin/env python3
"""Write merges.json (the 12:30 IST merge reel queue). Captions never name the final form."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAGS = "#satisfying #oddlysatisfying #merge #asmr #Cupnotic"
FOLLOW = "Follow @cupnotic so you don't miss it 👀"
# (id, opening lines, what the NEXT reel starts with)
REELS = [
    ("merge_501_animals", "🐭 It starts with a mouse. Where does it end?\n\nGuess the final form before it appears 👇", "an egg 🥚"),
    ("merge_502_egg", "🥚 It starts with an egg. Nobody guesses the last one.\n\nWhat did you think it would be? 👇", "a tiny microbe 🦠"),
    ("merge_503_evolution", "🦠 From a microbe to... what exactly?\n\nBe honest: did you guess the last one? 👇", "one coin 🪙"),
    ("merge_504_riches", "🪙 One coin. Seven upgrades. One painful ending.\n\nGuess the final form before it appears 👇", "a satellite 🛰️"),
    ("merge_505_space", "🛰️ Keep merging and something shows up out there...\n\nWhat's the final form? Guess first 👇", "a scooter 🛴"),
    ("merge_506_vehicles", "🛴 Scooter, bike, car... then what?\n\nGuess the last ride before it appears 👇", "a piece of candy 🍬"),
    ("merge_507_desserts", "🍬 It was THIS close 😩\n\nWhat do you think the final form was? Tell me 👇", "a blueberry 🫐"),
    ("merge_508_fruits", "🫐 Fruit lovers may not forgive this ending.\n\nRight or wrong? Pick a side 👇", "a shrimp 🦐"),
    ("merge_509_ocean", "🦐 The shark is not the final form.\n\nSo what is? Guess before it appears 👇", "a tent ⛺"),
    ("merge_510_buildings", "⛺ From a tent to... this?\n\nGuess the final form before it appears 👇", "a pencil ✏️"),
    ("merge_511_school", "✏️ It starts with a pencil. Where does school take you?\n\nGuess the final form before it appears 👇", "a battery 🔋"),
    ("merge_512_tech", "🔋 From a battery to... what?\n\nGuess the final form before it appears 👇", "a tiny ant 🐜"),
    ("merge_513_bugs", "🐜 It starts with an ant. Nobody guesses the last one.\n\nWhat do you think it is? 👇", "a candle 🕯️"),
    ("merge_514_fire", "🕯️ One candle. Seven upgrades. Where does it end?\n\nGuess the final form before it appears 👇", None),
]

queue = []
for rid, text, nxt in REELS:
    video, cover = f"merge_reels/media/{rid}.mp4", f"merge_reels/media/{rid}_cover.jpg"
    tail = f"Next one starts with {nxt}. {FOLLOW}" if nxt else "Follow @cupnotic for more 👀"
    queue.append({"id": rid, "video": video, "cover": cover, "caption": f"{text}\n\n{tail}\n\n{TAGS}"})
(ROOT / "merges.json").write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {len(queue)} posts to merges.json")
