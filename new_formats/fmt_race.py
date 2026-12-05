"""Merge Race: four labelled cups, each merging its own emoji chain. First cup to its final form wins.
Everything sits inside Instagram's safe zone (y 250-1500, clear of the right-hand buttons).
usage: python fmt_race.py check | scan | render THEME SEED"""
import sys, math, json
import numpy as np, cv2
from engine import *

# theme: (headline, [(cup label, 7-step chain)] x4)
# theme: (headline, [(cup label, 7-step chain)] x4, forced winner, forced runner-up). Physics is real;
# the winning cup and the second-placed cup take the forced labels.
THEMES = {
    "careers": ("PICK YOUR CAREER", [("ENGINEER", "✏️ 🔧 ⚙️ 💻 🖥️ 🤖 🚀"), ("DOCTOR", "🩹 💊 🩺 💉 🧪 🚑 🏥"),
                ("CA", "🧮 📒 📊 💼 🏦 💰 💎"), ("UPSC", "📰 📖 📝 🎓 🏛️ 🚓 👑")], "DOCTOR", "ENGINEER"),
    "plates": ("VEG OR NON-VEG?", [("VEG", "🫛 🧄 🧅 🥕 🌽 🥦 🎃"), ("NON-VEG", "🥚 🍤 🐟 🍗 🍖 🥩 🦃"),
                ("JUNK FOOD", "🍟 🌭 🌮 🍿 🍔 🍕 🥡"), ("SWEETS", "🍬 🍪 🍩 🧁 🍦 🍫 🎂")], "VEG", "NON-VEG"),
    "money": ("PICK YOUR MONEY STYLE", [("SAVER", "🪙 🐷 💵 💰 🏦 🏠 🏝️"), ("INVESTOR", "📈 💹 💵 💰 🏢 💎 🛥️"),
                ("SPENDER", "💳 🛍️ 👗 👠 📱 🚗 🛩️"), ("BUSINESS", "🍋 🥤 🛒 🏬 🏢 🏙️ 🌍")], "SPENDER", "SAVER"),
    "vibes": ("PICK YOUR VIBE", [("GAMER", "🕹️ 🎮 👾 🖥️ 🎧 🥇 🏆"), ("GYM", "🍌 🥚 🥤 🏃 💪 🏋️ 🦍"),
                ("STUDY", "✏️ 📒 📚 🎒 💻 🎓 💼"), ("MUSIC", "🎵 🎶 🥁 🎧 🎸 🎹 🎤")], "GAMER", "STUDY"),
    "seasons": ("PICK YOUR SEASON", [("SUMMER", "🧊 🍉 🥭 🍦 🏖️ 🌴 ☀️"), ("MONSOON", "💧 ☔ 🌧️ 🐸 ⛈️ 🌊 🌈"),
                ("WINTER", "❄️ 🧤 🧣 ☕ ⛄ 🏔️ 🥶"), ("SPRING", "🌱 🌼 🌸 🌷 🌻 🦋 🌳")], "WINTER", "SUMMER"),
    "siblings": ("WHO RULES THE HOUSE?", [("ELDEST", "📒 📚 🎒 💼 🏢 🏠 👑"), ("MIDDLE", "🙃 🤷 🎧 🎮 🍕 🛋️ 👻"),
                ("YOUNGEST", "🍭 🧸 🎈 🎮 📱 🛍️ 🦄"), ("ONLY CHILD", "🧸 🎁 🎮 📱 💻 🚗 🏰")], "YOUNGEST", "ELDEST"),
    "trips": ("PICK YOUR TRIP", [("BEACH", "🐚 🦀 🏐 ⛱️ 🏖️ 🌴 🏝️"), ("MOUNTAINS", "🌲 🐐 ⛺ 🏕️ ⛰️ 🏔️ 🗻"),
                ("CITY", "🚦 🚕 🏬 🏢 🌆 🌃 🏙️"), ("VILLAGE", "🌾 🐓 🐄 🚜 🛖 🏡 🌳")], "MOUNTAINS", "BEACH"),
    "personality": ("WHO ARE YOU?", [("EARLY BIRD", "🐓 ☕ 🍳 🏃 🧘 🌅 🌞"), ("NIGHT OWL", "🌙 ⭐ 🦉 🍜 🎮 🌃 🌌"),
                ("LAZY", "💤 😴 🛋️ 📺 🍿 🛏️ 🦥"), ("FOODIE", "🥐 🥞 🧇 🍜 🍕 🍔 🎂")], "NIGHT OWL", "EARLY BIRD"),
    "rides": ("PICK YOUR RIDE", [("ROAD", "🛴 🚲 🛵 🛺 🚗 🚚 🚌"), ("RAIL", "🚋 🚃 🚞 🚂 🚆 🚄 🚅"),
                ("WATER", "🛶 ⛵ 🚤 🛥️ ⛴️ 🛳️ 🚢"), ("AIR", "🪁 🎈 🪂 🚁 🛩️ ✈️ 🚀")], "RAIL", "ROAD"),
    "subjects": ("PICK YOUR SUBJECT", [("MATHS", "➕ ➗ 🔢 📐 🧮 💯 🏆"), ("SCIENCE", "🧪 🔬 🧬 ⚗️ 🔭 🚀 🌌"),
                ("ENGLISH", "✏️ 📝 📖 📚 🖋️ 📜 🎭"), ("HISTORY", "🏺 🗿 ⚔️ 🏰 🏯 👑 🏛️")], "MATHS", "SCIENCE"),
    "weekend": ("PICK YOUR WEEKEND", [("MOVIES", "🎟️ 🍿 🥤 📽️ 🎬 🎥 🏆"), ("PARTY", "🎈 🎉 🍕 🎶 🪩 🎆 🥳"),
                ("SLEEP", "💤 😴 🛏️ 🌙 ⭐ 🌌 🦥"), ("TRIP", "🎒 🗺️ 🚗 ⛺ 🏕️ 🏔️ 🌄")], "SLEEP", "PARTY"),
    "superpower": ("PICK YOUR SUPERPOWER", [("FLYING", "🪶 🐦 🎈 🪂 🚁 ✈️ 🚀"), ("INVISIBLE", "👀 🫥 👻 🌫️ 🪄 🎩 🦄"),
                ("STRENGTH", "💪 🥊 🏋️ 🦍 🦏 🐘 🦖"), ("TIME TRAVEL", "🕐 ⏳ 🕰️ 🏺 🏰 🚀 🌌")], "TIME TRAVEL", "FLYING"),
}
RAD = np.array([18, 24, 32, 42, 54, 69, 88], float); NL = len(RAD)
CX = [180, 420, 660, 900]; HALF = 106; TOP, BOT = 760, 1470
CARD_T, CARD_B = 395, 690
DROP = 0.15
COLS = [(255, 110, 110), (255, 200, 70), (90, 210, 255), (180, 140, 255)]

def segs():
    s = []
    for c in CX:
        s += [(c - HALF, TOP, c - HALF, BOT, 6), (c + HALF, TOP, c + HALF, BOT, 6), (c - HALF, BOT, c + HALF, BOT, 6)]
    return s

def simulate(seed, tmax=34.0, record=False):
    rs = np.random.default_rng(seed)
    w = World(400, g=1000, rest=.55, sub=8); w.set_segments(segs())
    lv = np.full(400, -1); born = np.zeros(400); ang = np.zeros(400); spin = np.zeros(400)
    best = np.zeros(4, int); first = [{0: 0.0} for _ in range(4)]
    cupof = np.full(400, -1)
    nxt = np.full(4, 0.6) + rs.uniform(0, .1, 4)
    merges = []; frames = []; win = None; t_end = None
    for f in range(int(tmax * FPS)):
        t = f / FPS
        if win is None:
            for c in range(4):
                if t >= nxt[c]:
                    i = w.add(CX[c] + rs.uniform(-55, 55), TOP - 30, rs.uniform(-30, 30), 300, RAD[0])
                    lv[i] = 0; cupof[i] = c; born[i] = t; ang[i] = rs.uniform(0, 6.28); spin[i] = rs.uniform(-2, 2)
                    nxt[c] += DROP * rs.uniform(.85, 1.15)
        ev, pairs = w.tick()
        fl = w.alive & (w.y > BOT - w.r - 8) & (w.vy > -60)
        for i in np.where(fl)[0]:
            w.vy[i] = -rs.uniform(250, 420); w.vx[i] += rs.uniform(-120, 120)
        done = set()
        for i, j in pairs:
            if i in done or j in done: continue
            if lv[i] == lv[j] and lv[i] < NL - 1 and t - born[i] > .2 and t - born[j] > .2 and win is None:
                L = lv[i] + 1; c = cupof[i]
                w.x[i] = (w.x[i] + w.x[j]) / 2; w.y[i] = (w.y[i] + w.y[j]) / 2
                w.vx[i] = (w.vx[i] + w.vx[j]) / 2 + rs.uniform(-150, 150); w.vy[i] = (w.vy[i] + w.vy[j]) / 2 - 250
                w.x[i] = np.clip(w.x[i], CX[c] - HALF + RAD[L] + 7, CX[c] + HALF - RAD[L] - 7)
                lv[i] = L; w.r[i] = RAD[L]; born[i] = t; spin[i] = rs.uniform(-2.5, 2.5)
                lv[j] = -1; w.alive[j] = False; done |= {i, j}
                merges.append((t, c, L, w.x[i], w.y[i]))
                if L > best[c]: best[c] = L; first[c].setdefault(L, t)
                if L == NL - 1: win = c; t_end = t; spin[i] = 0; ang[i] = 0
        ang += spin / FPS
        if record:
            al = np.where(w.alive)[0]
            frames.append((w.x[al].astype(np.float32), w.y[al].astype(np.float32), lv[al].copy(), cupof[al].copy(),
                           ang[al].copy(), (t - born[al]).astype(np.float32)))
        if win is not None and t > t_end + 2.6: break
        if np.any(w.alive & (w.y < TOP - 60) & (t - born > 1.5)): return None
    return dict(win=win, t_end=t_end, best=best, first=first, merges=merges, frames=frames)

def check():
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(EMOJI, 100)
    for k, (_, cups, *_) in THEMES.items():
        for lab, ch in cups:
            c = ch.split(); assert len(c) == NL, (k, lab, len(c))
            for e in c:
                im = Image.new("RGBA", (200, 200)); ImageDraw.Draw(im).text((20, 20), e, font=f, embedded_color=True)
                if (np.array(im)[..., 3] > 0).sum() < 300: print("MISSING", k, lab, e)
    print("checked", len(THEMES), "themes")

def scan():
    for seed in range(1, 80):
        r = simulate(seed)
        if r is None or r["win"] is None: print(seed, "none"); continue
        print(seed, "win cup", r["win"] + 1, "t %.1f" % r["t_end"], "best", [int(b) for b in r["best"]], flush=True)

def render(theme, seed):
    head, cups, want_win, want_run = THEMES[theme]
    name = f"race_{theme}"
    r = simulate(seed, record=True)
    frames, merges, first, win, t_end = r["frames"], r["merges"], r["first"], r["win"], r["t_end"]
    # second place: best level reached, ties broken by who got there first
    others = [k for k in range(4) if k != win]
    run = max(others, key=lambda k: (r["best"][k], -first[k][r["best"][k]]))
    names = [l for l, _ in cups]; order = [None] * 4
    order[win] = names.index(want_win); order[run] = names.index(want_run)
    rest = iter(i for i in range(4) if i not in (order[win], order[run]))
    order = [o if o is not None else next(rest) for o in order]
    chains = [cups[o][1].split() for o in order]; labels = [cups[o][0] for o in order]
    sprites = [[emoji(ch, RAD[L]) for L, ch in enumerate(cc)] for cc in chains]
    minis = [[emoji(ch, 19) for ch in cc] for cc in chains]
    bigs = [[emoji(ch, 46) for ch in cc] for cc in chains]
    bg = np.zeros((H, W, 3), np.float32); bg[:] = (12, 12, 18)
    hs = 96
    while font(hs).getlength(head) > 940: hs -= 4
    over(bg, text_layer([((540, 290), head, hs, (255, 255, 255), "mm"),
                         ((540, 357), "First cup to its final form wins", 46, (255, 210, 90), "mm", "SemiBold Condensed"),
                         ((540, 1525), "@cupnotic", 36, (80, 80, 100), "mm", "SemiBold")]))
    for k, c in enumerate(CX):
        col = COLS[k]
        cv2.rectangle(bg, (c - 112, CARD_T), (c + 112, CARD_B), (28, 28, 38), -1)
        cv2.rectangle(bg, (c - 112, CARD_T), (c + 112, CARD_T + 46), tuple(int(v * .35) for v in col), -1)
        lab = labels[k]; sz = 38 if len(lab) <= 7 else 32 if len(lab) <= 9 else 28
        over(bg, text_layer([((c, CARD_T + 24), lab, sz, col, "mm")]))
        cv2.polylines(bg, [np.array([(c - HALF, TOP - 20), (c - HALF, BOT), (c + HALF, BOT), (c + HALF, TOP - 20)], np.int32)],
                      False, col, 9, cv2.LINE_AA)
    vid = OUT / f"_silent_{name}.mp4"; wr = Writer(vid); tr = Track(len(frames) / FPS + 1)
    cover = None
    for fi, (xs, ys, ls, cs, an, ages) in enumerate(frames):
        t = fi / FPS; fr = bg.copy()
        for k, c in enumerate(CX):
            reached = max(L for L, tt in first[k].items() if tt <= t)
            pop_s = 1 + .5 * max(0, 1 - (t - first[k][reached]) / .3) if reached > 0 else 1
            stamp(fr, bigs[k][reached], c, CARD_T + 105, 0, pop_s)
            for L in range(NL):
                sx = c - 81 + (L % 4) * 54; sy = CARD_T + 190 + (L // 4) * 54
                last = L == NL - 1
                cv2.circle(fr, (sx, sy), 23, (255, 200, 60) if last else (80, 80, 95), 3 if last else 2, cv2.LINE_AA)
                if L <= reached: stamp(fr, minis[k][L], sx, sy)
                else: put_text(fr, "?", sx, sy, 30, (255, 200, 60) if last else (110, 110, 125))
        for i in np.argsort(ls):
            L = int(ls[i]); g = min(1, ages[i] / .25)
            sc = 1 if L == 0 else .7 + .3 * (1 + 2.7 * (g - 1) ** 3 + 1.7 * (g - 1) ** 2)
            stamp(fr, sprites[cs[i]][L], xs[i], ys[i], an[i], sc)
        for tt, k, L, x, y in merges:
            g = (t - tt) / .5
            if 0 <= g < 1:
                rr = int(RAD[L] * (.8 + .9 * (1 - (1 - g) ** 3))); e = rr + 6
                x0, y0, x1, y1 = max(0, int(x) - e), max(0, int(y) - e), min(W, int(x) + e), min(H, int(y) + e)
                m = np.zeros((y1 - y0, x1 - x0), np.uint8); cv2.circle(m, (int(x) - x0, int(y) - y0), rr, 255, 4, cv2.LINE_AA)
                fr[y0:y1, x0:x1] += m[..., None].astype(np.float32) / 255 * np.array(COLS[k]) * (1 - g)
        if win is not None and t >= t_end:
            g = t - t_end
            x0, x1 = CX[win] - 120, CX[win] + 120
            keep = fr[CARD_T - 10:BOT + 12, x0:x1].copy()
            fr *= .4
            fr[CARD_T - 10:BOT + 12, x0:x1] = keep
            cv2.rectangle(fr, (CX[win] - 112, CARD_T), (CX[win] + 112, CARD_B), (255, 210, 80), 6)
            ws = 130
            while font(ws).getlength(f"{labels[win]} WINS!") > 900: ws -= 6
            put_text(fr, f"{labels[win]} WINS!", 540, 1060, ws, COLS[win], stroke=7, scale=min(1, .4 + g * 4))
            put_text(fr, f"2ND: {labels[run]}", 540, 1185, 70, (235, 235, 245), stroke=5, alpha=min(1, max(0, (g - .3) * 3)))
        if fi == int(10 * FPS): cover = fr.copy()
        wr.write(fr)
    wr.close()
    for tt, k, L, x, y in merges:
        if L == NL - 1: continue
        f0 = [0, 520, 440, 370, 311, 262, 220][L] * [1, 1.12, 1.26, 1.41][k]
        tr.add(tt, pop(f0 * 2, .09) if L < 3 else pluck(f0, .3), [0, .25, .35, .5, .7, .85, 1][L])
        if L >= 4: tr.add(tt, bell(f0 * 2, .4), .4 + .1 * (L - 4))
    tr.add(t_end, seq(*[bell(f, .18) for f in (523, 659, 784, 1047)], gap=0), 1)
    tr.add(t_end + .75, bell(1047, 1.2), .8)
    wav = OUT / f"_{name}.wav"; tr.write(wav, len(frames) / FPS)
    mux(vid, wav, OUT / f"{name}.mp4"); save_cover(cover, OUT / f"{name}_cover.jpg")
    res = dict(id=name, winner=labels[win], runner_up=labels[run], t=round(t_end, 2), length=round(len(frames) / FPS, 1))
    print(json.dumps(res, ensure_ascii=False))
    with open(OUT / "race_results.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(res, ensure_ascii=False) + "\n")

if __name__ == "__main__":
    {"check": lambda: check(), "scan": lambda: scan()}.get(sys.argv[1], lambda: render(sys.argv[2], int(sys.argv[3])))()
