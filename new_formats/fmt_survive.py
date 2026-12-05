"""Survival ring: labelled balls bounce in a ring with a rotating gap. Escape = out. Last one inside wins.
Everything sits inside Instagram's safe zone (y 250-1500, clear of the right-hand buttons).
usage: python fmt_survive.py scan KIND | render KIND SEED"""
import sys, math, json
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from engine import *

CXR, CYR, RR = 540.0, 1100.0, 385.0
SYMF = "C:/Windows/Fonts/seguisym.ttf"
# win / run: forced winner and runner-up (last ball out). Physics is real; labels are assigned to balls.
KINDS = {
    "countries": dict(head="WHICH COUNTRY SURVIVES?", sub="Last one inside wins. Find yours", style="flag",
        labels=["INDIA", "PAKISTAN", "USA", "CHINA", "JAPAN", "AUSTRALIA", "UK", "BRAZIL", "FRANCE", "RUSSIA", "ITALY", "CANADA"],
        codes="IND PAK USA CHN JPN AUS GBR BRA FRA RUS ITA CAN".split(), win="INDIA", run="PAKISTAN"),
    "biryani": dict(head="WHICH BIRYANI SURVIVES?", sub="Last one inside wins. Find yours", style="text",
        labels=["CHICKEN BIRYANI", "PANEER BIRYANI", "MUTTON BIRYANI", "VEG BIRYANI", "EGG BIRYANI", "HYDERABADI",
                "LUCKNOWI", "KOLKATA BIRYANI", "MALABAR", "AMBUR", "PRAWN BIRYANI", "SOYA BIRYANI"],
        codes=["CHICKEN", "PANEER", "MUTTON", "VEG", "EGG", "HYDERA\nBADI", "LUCK\nNOWI", "KOLKATA", "MALABAR", "AMBUR",
               "PRAWN", "SOYA"], win="PANEER BIRYANI", run="CHICKEN BIRYANI"),
    "cities": dict(head="WHICH CITY SURVIVES?", sub="Last one inside wins. Find your city", style="text",
        labels=["MUMBAI", "DELHI", "BENGALURU", "KOLKATA", "CHENNAI", "HYDERABAD", "PUNE", "JAIPUR", "LUCKNOW",
                "AHMEDABAD", "CHANDIGARH", "INDORE"],
        codes="MUM DEL BLR KOL CHE HYD PUNE JAI LKO AMD CHD IDR".split(), win="HYDERABAD", run="BENGALURU"),
    "drinks": dict(head="BEST DRINK EVER?", sub="Last one inside wins. Find yours", style="text",
        labels=["CHAI", "COFFEE", "COLD COFFEE", "LASSI", "NIMBU PANI", "JUICE", "MILKSHAKE", "NARIYAL PANI", "CHAAS",
                "GREEN TEA", "HOT CHOCOLATE", "COLD DRINK"],
        codes=["CHAI", "COFFEE", "COLD\nCOFFEE", "LASSI", "NIMBU\nPANI", "JUICE", "MILK\nSHAKE", "NARIYAL\nPANI", "CHAAS",
               "GREEN\nTEA", "HOT\nCHOCO", "COLD\nDRINK"], win="COFFEE", run="CHAI"),
    "panipuri": dict(head="WHAT DO YOU CALL IT?", sub="Pani puri has many names. Last one inside wins", style="text",
        labels=["PANI PURI", "GOLGAPPA", "PUCHKA", "GUPCHUP", "PANI KE BATASHE", "PAKODI", "PHULKI", "PATASHI"],
        codes=["PANI\nPURI", "GOL\nGAPPA", "PUCHKA", "GUP\nCHUP", "BATA\nSHE", "PAKODI", "PHULKI", "PATASHI"],
        win="GOLGAPPA", run="PANI PURI"),
    "states": dict(head="BEST FOOD STATE?", sub="Last one inside wins. Find your state", style="text",
        labels=["MAHARASHTRA", "UTTAR PRADESH", "BIHAR", "DELHI", "PUNJAB", "GUJARAT", "RAJASTHAN", "KERALA",
                "TAMIL NADU", "KARNATAKA", "WEST BENGAL", "TELANGANA"],
        codes="MH UP BR DL PB GJ RJ KL TN KA WB TS".split(), win="PUNJAB", run="TAMIL NADU"),
    "zodiac": dict(head="FIND YOUR ZODIAC SIGN", sub="Last one inside = luckiest sign of 2027", style="symbol",
        labels="ARIES TAURUS GEMINI CANCER LEO VIRGO LIBRA SCORPIO SAGITTARIUS CAPRICORN AQUARIUS PISCES".split(),
        codes=list("♈♉♊♋♌♍♎♏♐♑♒♓"), win="VIRGO", run="SCORPIO"),
    "breakfast": dict(head="BEST BREAKFAST?", sub="Last one inside wins. Find yours", style="text",
        labels=["POHA", "PARATHA", "IDLI", "DOSA", "UPMA", "BREAD OMELETTE", "CHOLE BHATURE", "VADA PAV", "POORI SABZI",
                "SANDWICH", "CORNFLAKES", "MAGGI"],
        codes=["POHA", "PARATHA", "IDLI", "DOSA", "UPMA", "BREAD\nOMLET", "CHOLE\nBHATURE", "VADA\nPAV", "POORI\nSABZI",
               "SAND\nWICH", "CORN\nFLAKES", "MAGGI"], win="POHA", run="PARATHA"),
    "sports": dict(head="WHICH SPORT SURVIVES?", sub="Last one inside wins. Find yours", style="emoji",
        labels=["CRICKET", "FOOTBALL", "HOCKEY", "BADMINTON", "TENNIS", "CHESS", "BASKETBALL", "VOLLEYBALL", "WRESTLING",
                "BOXING", "TABLE TENNIS", "F1 RACING"],
        codes="🏏 ⚽ 🏑 🏸 🎾 ♟️ 🏀 🏐 🤼 🥊 🏓 🏎️".split(), win="FOOTBALL", run="CRICKET"),
    "pets": dict(head="BEST PET EVER?", sub="Last one inside wins. Find yours", style="emoji",
        labels=["DOG", "CAT", "RABBIT", "HAMSTER", "PARROT", "FISH", "TURTLE", "HORSE", "COW", "GOAT", "DUCK", "SNAKE"],
        codes="🐶 🐱 🐰 🐹 🦜 🐠 🐢 🐴 🐮 🐐 🦆 🐍".split(), win="CAT", run="DOG"),
    "sweets": dict(head="BEST INDIAN SWEET?", sub="Last one inside wins. Find yours", style="text",
        labels=["GULAB JAMUN", "RASGULLA", "JALEBI", "KAJU KATLI", "LADOO", "BARFI", "RASMALAI", "GAJAR HALWA", "KHEER",
                "MYSORE PAK", "PEDA", "SOAN PAPDI"],
        codes=["GULAB\nJAMUN", "RAS\nGULLA", "JALEBI", "KAJU\nKATLI", "LADOO", "BARFI", "RAS\nMALAI", "HALWA", "KHEER",
               "MYSORE\nPAK", "PEDA", "SOAN\nPAPDI"], win="RASGULLA", run="GULAB JAMUN"),
}

def setup(kind):
    K = KINDS[kind]; n = len(K["labels"])
    K.setdefault("codes", K["labels"])
    K["r"] = 40 if n <= 12 else 31 if n <= 26 else 28
    K["gap0"], K["gapk"], K["om"] = (.21, .007, .9) if n <= 12 else (.24, .007, 1.0)
    return K

# ---------------------------------------------------------------- ball looks

def star(cx, cy, ro, ri, k=5, rot=-math.pi / 2):
    return [(cx + (ro if j % 2 == 0 else ri) * math.cos(rot + j * math.pi / k), cy + (ro if j % 2 == 0 else ri) * math.sin(rot + j * math.pi / k))
            for j in range(2 * k)]

def flag(code, S):
    im = Image.new("RGB", (S, S), (255, 255, 255)); d = ImageDraw.Draw(im)
    def hs(*c):
        for q, col in enumerate(c): d.rectangle([0, q * S / len(c), S, (q + 1) * S / len(c)], fill=col)
    def vs(*c):
        for q, col in enumerate(c): d.rectangle([q * S / len(c), 0, (q + 1) * S / len(c), S], fill=col)
    def union(x0, y0, x1, y1):
        w, h = x1 - x0, y1 - y0
        d.rectangle([x0, y0, x1, y1], fill=(1, 33, 105))
        d.line([x0, y0, x1, y1], fill="white", width=int(w * .2)); d.line([x0, y1, x1, y0], fill="white", width=int(w * .2))
        d.line([x0, y0, x1, y1], fill=(200, 16, 46), width=int(w * .07)); d.line([x0, y1, x1, y0], fill=(200, 16, 46), width=int(w * .07))
        d.rectangle([x0 + w * .4, y0, x0 + w * .6, y1], fill="white"); d.rectangle([x0, y0 + h * .4, x1, y0 + h * .6], fill="white")
        d.rectangle([x0 + w * .45, y0, x0 + w * .55, y1], fill=(200, 16, 46)); d.rectangle([x0, y0 + h * .45, x1, y0 + h * .55], fill=(200, 16, 46))
    if code == "IND":
        hs((255, 153, 51), (255, 255, 255), (19, 136, 8)); c = S / 2; r = S * .13
        d.ellipse([c - r, c - r, c + r, c + r], outline=(0, 0, 128), width=max(2, S // 60))
        for a in range(24): d.line([c, c, c + r * math.cos(a * math.pi / 12), c + r * math.sin(a * math.pi / 12)], fill=(0, 0, 128), width=1)
    elif code == "USA":
        for q in range(13): d.rectangle([0, q * S / 13, S, (q + 1) * S / 13], fill=(178, 34, 52) if q % 2 == 0 else "white")
        d.rectangle([0, 0, S * .5, S * 7 / 13], fill=(60, 59, 110))
        for a in range(5):
            for b in range(4):
                x, y = S * (.06 + .1 * a), S * (.07 + .13 * b); d.ellipse([x - 2, y - 2, x + 2, y + 2], fill="white")
    elif code == "CHN":
        d.rectangle([0, 0, S, S], fill=(222, 41, 16)); d.polygon(star(S * .3, S * .35, S * .16, S * .065), fill=(255, 222, 0))
        for a, b in ((.52, .2), (.6, .3), (.6, .44), (.52, .54)): d.polygon(star(S * a, S * b, S * .05, S * .02), fill=(255, 222, 0))
    elif code == "PAK":
        d.rectangle([0, 0, S, S], fill=(1, 65, 28)); d.rectangle([0, 0, S * .27, S], fill="white")
        cx, cy, r1 = S * .62, S * .52, S * .24; d.ellipse([cx - r1, cy - r1, cx + r1, cy + r1], fill="white")
        cx2, cy2, r2 = S * .67, S * .46, S * .21; d.ellipse([cx2 - r2, cy2 - r2, cx2 + r2, cy2 + r2], fill=(1, 65, 28))
        d.polygon(star(S * .71, S * .43, S * .08, S * .035, 5, -math.pi / 2 + .5), fill="white")
    elif code == "JPN":
        c = S / 2; r = S * .28; d.ellipse([c - r, c - r, c + r, c + r], fill=(188, 0, 45))
    elif code == "GER": hs((0, 0, 0), (221, 0, 0), (255, 206, 0))
    elif code == "FRA": vs((0, 85, 164), (255, 255, 255), (239, 65, 53))
    elif code == "BRA":
        d.rectangle([0, 0, S, S], fill=(0, 156, 59)); d.polygon([(S * .5, S * .1), (S * .92, S * .5), (S * .5, S * .9), (S * .08, S * .5)], fill=(255, 223, 0))
        c = S / 2; r = S * .22; d.ellipse([c - r, c - r, c + r, c + r], fill=(0, 39, 118))
        d.arc([c - r * 1.6, c - r * .6, c + r * 1.4, c + r * 2.4], 200, 330, fill="white", width=max(2, S // 40))
    elif code == "AUS":
        d.rectangle([0, 0, S, S], fill=(0, 0, 139)); union(0, 0, S * .5, S * .5)
        d.polygon(star(S * .25, S * .75, S * .11, S * .05, 7), fill="white")
        for a, b in ((.75, .25), (.62, .5), (.88, .45), (.75, .82)): d.polygon(star(S * a, S * b, S * .06, S * .027, 7), fill="white")
    elif code == "GBR": union(0, 0, S, S)
    elif code == "RUS": hs((255, 255, 255), (0, 57, 166), (213, 43, 30))
    elif code == "ITA": vs((0, 146, 70), (255, 255, 255), (206, 43, 55))
    elif code == "CAN":
        vs((216, 6, 33), (255, 255, 255), (255, 255, 255), (216, 6, 33)); d.rectangle([S * .27, 0, S * .73, S], fill="white")
        d.polygon(star(S * .5, S * .47, S * .2, S * .09, 7), fill=(216, 6, 33)); d.rectangle([S * .48, S * .55, S * .52, S * .72], fill=(216, 6, 33))
    return np.array(im).astype(np.float32)

def disc(rgb_sq, outline=None):
    """Turn a square RGB image into a shaded glossy disc sprite (RGBA)."""
    n = rgb_sq.shape[0]; c = n / 2; rr = n / 2 - 2
    yy, xx = np.mgrid[0:n, 0:n] + .5; d = np.hypot(xx - c, yy - c)
    a = np.clip(rr - d + .5, 0, 1)
    hl = np.exp(-((xx - c + rr * .35) ** 2 + (yy - c + rr * .38) ** 2) / (2 * (rr * .3) ** 2))
    shade = .8 + .25 * np.clip(1 - d / rr, 0, 1) ** .5
    rgb = rgb_sq * shade[..., None] + 255 * .35 * hl[..., None]
    rim = np.clip(1 - np.abs(d - rr + 1.5) / 1.5, 0, 1)[..., None]
    rgb = rgb * (1 - .4 * rim) + (np.array(outline, np.float32) * rim * .9 if outline else 0)
    return np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.float32)

def lum(c): return .3 * c[0] + .59 * c[1] + .11 * c[2]

def fit_font(txt, maxw, start, var="Bold Condensed"):
    s = start
    while s > 10:
        f = font(s, var); w = max(f.getbbox(line)[2] - f.getbbox(line)[0] for line in txt.split("\n"))
        if w <= maxw: return f
        s -= 2
    return font(10, var)

def ball_look(K, i, r):
    """Sprite (RGBA float) of ball i at radius r, label baked in."""
    S = int(2 * r + 4); style = K["style"]; n = len(K["labels"])
    if style == "flag":
        return disc(flag(K["codes"][i], S))
    base = K["rgb"][i] if style == "colour" else hsv(i / n, .6, 1.0)
    if style == "emoji":
        base = hsv(i / n, .25, 1.0)
    sq = np.zeros((S, S, 3), np.float32) + np.array(base, np.float32)
    sp = disc(sq, outline=(200, 200, 200) if style == "colour" and lum(base) < 60 else None)
    im = Image.fromarray(np.clip(sp, 0, 255).astype(np.uint8), "RGBA"); d = ImageDraw.Draw(im)
    ink = (20, 20, 30) if lum(base) > 140 else (255, 255, 255)
    if style == "emoji":
        e = emoji(K["codes"][i], r * .78); eh, ew = e.shape[:2]
        arr = np.array(im).astype(np.float32); y0, x0 = (S - eh) // 2, (S - ew) // 2
        a = e[..., 3:] / 255; arr[y0:y0 + eh, x0:x0 + ew, :3] = arr[y0:y0 + eh, x0:x0 + ew, :3] * (1 - a) + e[..., :3] * a
        return arr
    if style == "symbol":
        f = ImageFont.truetype(SYMF, int(r * 1.1)); d.text((S / 2, S / 2), K["codes"][i], font=f, fill=ink, anchor="mm")
    else:
        txt = "" if style == "colour" else K["codes"][i]
        if style == "colour":
            txt = K["labels"][i].replace(" ", "\n")
        f = fit_font(txt, 2 * r * .8, int(r * (1.1 if len(txt) <= 2 else .62)))
        d.multiline_text((S / 2, S / 2), txt, font=f, fill=ink, anchor="mm", align="center", spacing=0)
    return np.array(im).astype(np.float32)

def small(sp, r):
    n = int(2 * r + 4); return cv2.resize(sp, (n, n), interpolation=cv2.INTER_AREA)

# ---------------------------------------------------------------- simulation

def gap_half(K, t): return K["gap0"] + K["gapk"] * t

def simulate(kind, seed, tmax=70.0, record=False):
    K = setup(kind); n = len(K["labels"]); rs = np.random.default_rng(seed); r = K["r"]
    w = World(n, g=850, rest=.98, sub=10)
    for i in range(n):
        while True:
            a = rs.uniform(0, 6.28); dd = rs.uniform(0, RR - r - 20)
            x, y = CXR + dd * math.cos(a), CYR + dd * math.sin(a)
            if all(math.hypot(x - w.x[j], y - w.y[j]) > 2 * r + 4 for j in range(i)): break
        sp = rs.uniform(300, 600); b = rs.uniform(0, 6.28)
        w.add(x, y, sp * math.cos(b), sp * math.sin(b), r)
    out = []; ghosts = {}; frames = []; bounces = []; hold = 1.2
    for f in range(int(tmax * FPS)):
        t = f / FPS
        gc = K["om"] * max(0, t - hold) - math.pi / 2; gh = gap_half(K, t - hold) if t > hold else 0.0
        w.ring[:] = (CXR, CYR, RR, gc, gh, 1)
        ends = [(CXR + RR * math.cos(gc + s * gh), CYR + RR * math.sin(gc + s * gh)) * 2 + (6,) for s in (-1, 1)] if gh > 0 else []
        w.set_segments(ends if ends else np.zeros((0, 5)))
        ev, _ = w.tick()
        for kd, i, k2, sp in ev:
            if kd == 2: bounces.append((t, int(i), sp))
        for i in np.where(w.alive)[0]:
            v = math.hypot(w.vx[i], w.vy[i])
            if v < 250: w.vx[i] *= 1.02; w.vy[i] *= 1.02
            if v > 1400: w.vx[i] *= .98; w.vy[i] *= .98
            if math.hypot(w.x[i] - CXR, w.y[i] - CYR) > RR + r + 4:
                w.alive[i] = False; out.append((t, int(i))); ghosts[int(i)] = [w.x[i], w.y[i], w.vx[i], w.vy[i], t]
        for i, gq in ghosts.items():
            gq[3] += 1500 / FPS; gq[0] += gq[2] / FPS; gq[1] += gq[3] / FPS
        if record:
            frames.append((w.x.copy(), w.y.copy(), w.alive.copy(), {i: tuple(v) for i, v in ghosts.items()}, gc, gh))
        if w.alive.sum() == 1:
            return dict(out=out, winner=int(np.where(w.alive)[0][0]), t_end=t, frames=frames, bounces=bounces)
    return None

def scan(kind):
    for seed in range(1, 80):
        res = simulate(kind, seed)
        if res is None: print(seed, "no finish"); continue
        ts = [t for t, _ in res["out"]]
        print(seed, "end %.1f" % res["t_end"], "winner ball", res["winner"], "final duel %.1f" % (res["t_end"] - ts[-2]), flush=True)

# ---------------------------------------------------------------- render

def render(kind, seed):
    K = setup(kind); labels = K["labels"]; n = len(labels); r = K["r"]; name = f"survive_{kind}"
    res = simulate(kind, seed, record=True)
    frames, out, winner, t_end = res["frames"], res["out"], res["winner"], res["t_end"]
    # which label each ball wears: identity, except a forced winner takes the winning ball
    lab_of = list(range(n))
    for ball, want in ((winner, K.get("win")), (out[-1][1], K.get("run"))):
        if want:
            j = lab_of.index(labels.index(want)); lab_of[ball], lab_of[j] = lab_of[j], lab_of[ball]
    ball_of = {lab_of[i]: i for i in range(n)}
    sprites = [ball_look(K, lab_of[i], r) for i in range(n)]
    t_out = {i: t for t, i in out}
    # chips
    pill = n <= 12
    per_row = 4 if pill else (9 if n <= 27 else 8)
    cw = 1000 // per_row; row_h = 62 if pill else 60; chy0 = 422
    def chip_pos(L): return 40 + cw * (L % per_row) + cw // 2, chy0 + row_h * (L // per_row)
    rows = math.ceil(n / per_row); left_y = chy0 + row_h * (rows - 1) + 62
    chip_sp = [small(ball_look(K, L, r), 21 if pill else 23) for L in range(n)]
    bg = np.zeros((H, W, 3), np.float32); bg[:] = (12, 12, 20)
    hs = 92
    while font(hs).getlength(K["head"]) > 940: hs -= 4
    over(bg, text_layer([((540, 285), K["head"], hs, (255, 255, 255), "mm"),
                         ((540, 357), K["sub"], 46, (255, 210, 90), "mm", "SemiBold Condensed"),
                         ((540, 1530), "@cupnotic", 36, (80, 80, 100), "mm", "SemiBold")]))
    chip_lab = [text_img(labels[L], 26 if len(labels[L]) <= 11 else 23, (235, 235, 245)) for L in range(n)]
    chip_lab_off = [text_img(labels[L], 26 if len(labels[L]) <= 11 else 23, (95, 95, 105)) for L in range(n)]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); dist = np.hypot(xx - CXR, yy - CYR); ang = np.arctan2(yy - CYR, xx - CXR)
    ringm = np.clip(5 - np.abs(dist - RR), 0, 1) + .35 * np.exp(-((dist - RR) / 12) ** 2)
    py, px = np.where(ringm > .01); rv = np.minimum(ringm[py, px], 1)[:, None]; ra = ang[py, px]
    name_lab = [text_img(labels[lab_of[i]], 24, (255, 255, 255), stroke=3) for i in range(n)] if K["style"] == "flag" else None
    HOLD = 3.2; total = len(frames) + int(HOLD * FPS); f_end = len(frames) - 1
    vid = OUT / f"_silent_{name}.mp4"; wr = Writer(vid); tr = Track(total / FPS + 1)
    cover = None
    for fi in range(total):
        t = fi / FPS; src = min(fi, f_end)
        xs, ys, al, gh_, gc, gh = frames[src]
        fr = bg.copy()
        d = (ra - gc + np.pi) % (2 * np.pi) - np.pi
        vis = (np.abs(d) > gh)[:, None]
        hue = (ra / (2 * np.pi) + min(t, t_end) * .05) % 1
        rc = np.stack([.55 + .45 * np.cos(2 * np.pi * (hue + q)) for q in (0, .33, .66)], 1) * 255
        fr[py, px] = fr[py, px] * (1 - rv * vis) + rc * rv * vis
        for L in range(n):
            cx, cy = chip_pos(L); b = ball_of[L]; gone = b in t_out and t >= t_out[b]
            won = b == winner and fi >= f_end
            if pill:
                x0, x1 = cx - cw // 2 + 6, cx + cw // 2 - 6
                cv2.rectangle(fr, (x0, cy - 25), (x1, cy + 25), (60, 50, 20) if won else (26, 26, 36), -1)
                if won: cv2.rectangle(fr, (x0, cy - 25), (x1, cy + 25), (255, 210, 80), 3)
                sp = chip_sp[L]; over(fr, sp, x0 + 6, cy - sp.shape[0] // 2, .3 if gone else 1)
                tl = chip_lab_off[L] if gone else chip_lab[L]
                over(fr, tl, x0 + 52, cy - tl.shape[0] // 2)
                if gone: cv2.line(fr, (x0 + 50, cy + 1), (min(x1 - 6, x0 + 52 + tl.shape[1] - 18), cy + 1), (255, 80, 80), 3, cv2.LINE_AA)
            else:
                sp = chip_sp[L]; over(fr, sp, cx - sp.shape[0] // 2, cy - sp.shape[0] // 2, .25 if gone else 1)
                if gone: cv2.line(fr, (cx - 20, cy - 20), (cx + 20, cy + 20), (255, 80, 80), 4, cv2.LINE_AA)
                if won: cv2.circle(fr, (cx, cy), 30, (255, 210, 80), 4, cv2.LINE_AA)
        alive_n = int(al.sum())
        put_text(fr, f"{alive_n} LEFT", 540, left_y, 50, (255, 255, 255) if alive_n > 3 else (255, 120, 120))
        for i in range(n):
            if i == winner and fi >= f_end: continue
            if al[i]: x, y, a = xs[i], ys[i], 1.0
            elif i in gh_:
                x, y = gh_[i][0], gh_[i][1]; a = max(0, 1 - (t - gh_[i][4]) / .8)
                if a <= 0 or y > H + 80: continue
            else: continue
            sp = sprites[i]; h = sp.shape[0]
            over(fr, sp, int(x - h / 2), int(y - h / 2), a)
            if name_lab: L = name_lab[i]; over(fr, L, int(x - L.shape[1] / 2), int(y + r - 4), a)
            if not al[i]: put_text(fr, "OUT", x, y - r - 28, 42, (255, 90, 90), stroke=3, alpha=a)
        if fi >= f_end:
            g = (fi - f_end) / FPS; k = min(1, g / .6); k = 1 - (1 - k) ** 3
            fr *= .45
            wx, wy = xs[winner] + (CXR - xs[winner]) * k, ys[winner] + (CYR - 40 - ys[winner]) * k
            sc = 1 + 1.6 * k; sp = cv2.resize(sprites[winner], None, fx=sc, fy=sc, interpolation=cv2.INTER_LINEAR)
            h = sp.shape[0]; over(fr, sp, int(wx - h / 2), int(wy - h / 2))
            cv2.circle(fr, (int(wx), int(wy)), int(r * sc + 12 + 5 * math.sin(g * 8)), (255, 210, 80), 6, cv2.LINE_AA)
            if k >= 1:
                nm = labels[lab_of[winner]]
                ws = 124
                while font(ws).getlength(f"{nm} WINS!") > 900: ws -= 6
                put_text(fr, f"{nm} WINS!", 540, CYR + 170, ws, (255, 210, 80), stroke=7, scale=min(1, .4 + (g - .6) * 4))
                put_text(fr, f"2ND: {labels[lab_of[out[-1][1]]]}", 540, CYR + 280, 64, (230, 230, 240), stroke=4,
                         alpha=min(1, max(0, (g - .9) * 3)))
        if fi == int(6 * FPS): cover = fr.copy()
        wr.write(fr)
    wr.close()
    pent = [0, 2, 4, 7, 9]
    notes = [262 * 2 ** ((pent[i % 5] + 12 * (i // 5 % 3)) / 12) for i in range(n)]
    last = {}
    for t, i, sp in res["bounces"]:
        if t > t_end: break
        if t - last.get(i, -1) < .08: continue
        last[i] = t; tr.add(t, pluck(notes[i], .35), min(.6, .15 + sp / 2500))
    for t, i in out:
        o = tone([500, 120], .45, "tri"); nz = noise(.3, 100, 800) * .4; o[:len(nz)] += nz
        tr.add(t, norm(o), .8)
    tr.add(t_end, seq(*[bell(f, .2) for f in (523, 659, 784, 1047)], gap=0), 1)
    tr.add(t_end + .85, bell(1047, 1.4), .8)
    wav = OUT / f"_{name}.wav"; tr.write(wav, total / FPS)
    mux(vid, wav, OUT / f"{name}.mp4"); save_cover(cover, OUT / f"{name}_cover.jpg")
    final2 = [labels[lab_of[out[-1][1]]], labels[lab_of[winner]]]
    resd = dict(id=name, winner=labels[lab_of[winner]], runner_up=final2[0], t=round(t_end, 1), length=round(total / FPS, 1),
                out_order=[labels[lab_of[i]] for _, i in out])
    print(json.dumps(resd, ensure_ascii=False))
    with open(OUT / "survive_results.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(resd, ensure_ascii=False) + "\n")

if __name__ == "__main__":
    if sys.argv[1] == "scan": scan(sys.argv[2])
    elif sys.argv[1] == "look":  # contact sheet of every ball look for KIND
        K = setup(sys.argv[2]); fr = np.zeros((300, 1100, 3), np.float32) + 20
        for i in range(len(K["labels"])):
            sp = ball_look(K, i, 40); over(fr, sp, 10 + (i % 12) * 90, 10 + (i // 12) * 90)
        save_cover(fr, sys.argv[3])
    else: render(sys.argv[2], int(sys.argv[3]))
