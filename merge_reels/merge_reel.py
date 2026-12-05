"""Merge reels: items fall into a ring, matching pairs merge and grow until the final form.
usage: python merge_reel.py sheet FILE | sim | render [theme ...]   (then merge_audio.py adds sound)"""
import sys, math, subprocess, colorsys
from pathlib import Path
import numpy as np, cv2
from numba import njit
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
W, H, FPS, SR = 1080, 1920, 60, 44100
CX, CY, R, HW, TOP = 540.0, 900.0, 490.0, 98.0, 110.0
CY_I = int(CY)
LIP = CY - math.sqrt(R * R - HW * HW)
RAD = np.array([30, 46, 64, 86, 110, 136, 166, 235], float)
N = len(RAD)
FAST, SLOW = 0.135, 0.2  # seconds between drops: first 14s, then after
THEMES = {
    "animals": "🐁 🐇 🐈 🐖 🐎 🦏 🐘 🦕", "vehicles": "🛴 🚲 🛵 🚗 🚌 🚂 ✈ 🛸",
    "space": "🛰 ☄ 🌑 🌍 🪐 🌟 ☀ 👽", "fruits": "🫐 🍒 🍓 🍋 🍑 🍎 🍍 🍕",
    "ocean": "🦐 🦀 🐠 🐙 🐢 🐬 🦈 🧜", "evolution": "🦠 🪱 🐟 🦎 🐀 🐒 🦍 🤖",
    "buildings": "⛺ 🛖 🏠 🏫 🏢 🏟 🏰 🗿", "egg": "🥚 🐣 🐥 🐦 🦉 🦅 🦖 🍗",
    "riches": "🪙 💵 💰 💳 💍 🏆 💎 💸", "desserts": "🍬 🍪 🍩 🧁 🍦 🍰 🍫 🦷",
    "school": "✏️ 📒 📚 🎒 🎓 💼 💰 🏝️", "tech": "🔋 💡 📻 📺 📱 💻 🤖 🧠",
    "bugs": "🐜 🐞 🦋 🦎 🐍 🐊 🦖 🐉", "fire": "🕯️ 🔥 🧨 🎆 🌋 ☄️ ☀️ 🌌"}
TEXT = "What's the final form?"
HANDLE = "@cupnotic"
FAIL = {"desserts"}  # these cut just before the last merge; the final form is never shown
TAIL, FREEZE = 0.8, 1.0  # seconds after the final form / held on the near miss
MEDIA = HERE / "media"


@njit(cache=True)
def simulate(seed, rad, fast, slow, tmax):
    np.random.seed(seed)
    n_lv, M = len(rad), 160
    x = np.zeros(M); y = np.zeros(M); vx = np.zeros(M); vy = np.zeros(M); a = np.zeros(M); w = np.zeros(M)
    born = np.zeros(M); lv = np.full(M, -1)
    F = int(tmax * 60)
    log = np.zeros((F, M, 5), np.float32); log[:, :, 4] = -1
    ev = np.zeros((20000, 5)); ne = 0  # t, kind(0 bounce,1 merge), strength/level, x, y
    dt = 1 / 480.0; nxt = 0.0; end = -1.0; last = F
    for f in range(F):
        t = f / 60
        if t >= nxt and end < 0:
            for i in range(M):
                if lv[i] < 0:
                    lv[i] = 0; x[i] = 540 + np.random.uniform(-25, 25); y[i] = 40; vx[i] = np.random.uniform(-40, 40)
                    vy[i] = 420; a[i] = np.random.uniform(0, 6.28); w[i] = np.random.uniform(-2, 2); born[i] = t
                    break
            nxt += fast if t < 14 else slow
        for s in range(8):
            for i in range(M):
                if lv[i] < 0: continue
                r = rad[lv[i]]
                vy[i] += 900 * dt
                sp = math.sqrt(vx[i] ** 2 + vy[i] ** 2)
                if sp > 1500: vx[i] *= 1500 / sp; vy[i] *= 1500 / sp
                x[i] += vx[i] * dt; y[i] += vy[i] * dt; a[i] += w[i] * dt
                dx = x[i] - 540; dy = y[i] - 900; d = math.sqrt(dx * dx + dy * dy)
                LIPY = 900 - math.sqrt(490.0 ** 2 - 98.0 ** 2)
                if y[i] < LIPY and abs(dx) < 98:
                    if r > 92: y[i] += 300 * dt; vy[i] = max(vy[i], 200.0)
                    lim = max(98 - r - 4, 0.0)
                    if abs(dx) > lim:
                        sg = 1.0 if dx > 0 else -1.0
                        x[i] = 540 + sg * lim
                        if vx[i] * sg > 0: vx[i] *= -0.8
                    if y[i] < 40 and vy[i] < 0: vy[i] *= -0.5
                else:
                    if dy < 0 and abs(dx) < 98 * d / 490.0:
                        for sg in (-1.0, 1.0):
                            ex = x[i] - (540 + sg * 98); ey = y[i] - LIPY; e = math.sqrt(ex * ex + ey * ey) + 1e-9
                            if e < r:
                                nx = ex / e; ny = ey / e; x[i] += nx * (r - e); y[i] += ny * (r - e)
                                vn = vx[i] * nx + vy[i] * ny
                                if vn < 0: vx[i] -= 1.85 * vn * nx; vy[i] -= 1.85 * vn * ny
                    elif d > 490 - r - 5:
                        nx = dx / d; ny = dy / d; k = d - (490 - r - 5)
                        x[i] -= nx * k; y[i] -= ny * k
                        vn = vx[i] * nx + vy[i] * ny
                        if vn > 0:
                            # lively floor: weak hits are boosted so nothing comes to rest
                            out = vn * 0.9
                            if ny > 0.2 and out < 330: out = 330 + np.random.uniform(0, 120)
                            vx[i] -= (vn + out) * nx; vy[i] -= (vn + out) * ny
                            vt = -vx[i] * ny + vy[i] * nx
                            w[i] += (-vt / r - w[i]) * 0.15
                            if vn > 120 and ne < 19990:
                                ev[ne, 0] = t + s * dt; ev[ne, 1] = 0; ev[ne, 2] = vn; ev[ne, 3] = lv[i]; ne += 1
            for i in range(M):
                if lv[i] < 0: continue
                for j in range(i + 1, M):
                    if lv[j] < 0: continue
                    dx = x[j] - x[i]; dy = y[j] - y[i]; rr = rad[lv[i]] + rad[lv[j]]
                    if abs(dx) > rr or abs(dy) > rr: continue
                    d = math.sqrt(dx * dx + dy * dy) + 1e-9
                    if d >= rr: continue
                    if lv[i] == lv[j] and lv[i] < n_lv - 1 and t - born[i] > 0.25 and t - born[j] > 0.25 and max(y[i], y[j]) > 150:
                        x[i] = (x[i] + x[j]) / 2; y[i] = (y[i] + y[j]) / 2
                        vx[i] = (vx[i] + vx[j]) / 2 + np.random.uniform(-250, 250); vy[i] = (vy[i] + vy[j]) / 2 - 250
                        w[i] = np.random.uniform(-2.5, 2.5); lv[i] += 1; lv[j] = -1; born[i] = t
                        ev[ne, 0] = t + s * dt; ev[ne, 1] = 1; ev[ne, 2] = lv[i]; ev[ne, 3] = x[i]; ev[ne, 4] = y[i]; ne += 1
                        if lv[i] == n_lv - 1: end = t; a[i] = 0; w[i] = 0.25; vx[i] = 0; vy[i] = -100; last = min(F, f + 60)
                        continue
                    nx = dx / d; ny = dy / d
                    mi = rad[lv[i]] ** 2; mj = rad[lv[j]] ** 2; k = (rr - d) * 0.5
                    x[i] -= nx * k * mj / (mi + mj); y[i] -= ny * k * mj / (mi + mj)
                    x[j] += nx * k * mi / (mi + mj); y[j] += ny * k * mi / (mi + mj)
                    vn = (vx[j] - vx[i]) * nx + (vy[j] - vy[i]) * ny
                    if vn < 0:
                        J = -1.88 * vn * mi * mj / (mi + mj)
                        vx[i] -= J * nx / mi; vy[i] -= J * ny / mi; vx[j] += J * nx / mj; vy[j] += J * ny / mj
                        vt = -(vx[j] - vx[i]) * ny + (vy[j] - vy[i]) * nx
                        w[i] += vt / rad[lv[i]] * 0.04; w[j] += vt / rad[lv[j]] * 0.04
                        if vn < -250 and ne < 19990:
                            ev[ne, 0] = t; ev[ne, 1] = 0; ev[ne, 2] = -vn; ev[ne, 3] = min(lv[i], lv[j]); ne += 1
        for i in range(M):
            if w[i] > 5: w[i] = 5
            if w[i] < -5: w[i] = -5
            if lv[i] >= 0:
                log[f, i, 0] = x[i]; log[f, i, 1] = y[i]; log[f, i, 2] = a[i]; log[f, i, 3] = t - born[i]; log[f, i, 4] = lv[i]
        if f >= last: return log[:f], ev[:ne], end
    return log, ev[:ne], end


def pick(k, name):
    """First run that finishes in 24-30s. Returns the frames to show, the sound events, and when the final form appears (None if cut)."""
    for seed in range(k * 1000 + 1, k * 1000 + 900):
        log, ev, end = simulate(seed, RAD, FAST, SLOW, 34)
        if not 24 < end < 30: continue
        if name in FAIL:
            f = round(end * FPS) - 1
            log = np.concatenate([log[:f], np.repeat(log[f - 1:f], int(FREEZE * FPS), 0)])
            return seed, log, ev[ev[:, 0] < f / FPS], None
        return seed, log[:round((end + TAIL) * FPS)], ev, end
    raise RuntimeError("no seed")


def emoji(ch, r):
    f = ImageFont.truetype("C:/Windows/Fonts/seguiemj.ttf", 600)
    im = Image.new("RGBA", (1000, 1000)); ImageDraw.Draw(im).text((120, 120), ch, font=f, embedded_color=True)
    im = im.crop(im.getbbox())
    s = 2 * r / (0.55 * max(im.size) + 0.45 * math.hypot(*im.size))   # between box fit and circle fit
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    b = np.array(im).astype(np.float32); b[..., :3] *= b[..., 3:] / 255
    p = np.zeros((b.shape[0] + 4, b.shape[1] + 4, 4), np.float32); p[2:-2, 2:-2] = b
    return p


def stamp(fr, sp, x, y, ang, sc, white=0.0):
    h, w = sp.shape[:2]; ext = int(math.hypot(w, h) * sc / 2) + 3
    x0, y0 = max(0, int(x) - ext), max(0, int(y) - ext); x1, y1 = min(W, int(x) + ext), min(H, int(y) + ext)
    if x1 <= x0 or y1 <= y0: return
    c, s = math.cos(ang) * sc, math.sin(ang) * sc
    m = np.array([[c, -s, x - x0 - c * w / 2 + s * h / 2], [s, c, y - y0 - s * w / 2 - c * h / 2]])
    o = cv2.warpAffine(sp, m, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
    al = o[..., 3:] / 255; col = o[..., :3] * (1 - white) + 255 * al * white
    roi = fr[y0:y1, x0:x1]; roi[:] = roi * (1 - al) + col


WM_Y, WM_ALPHA, WM_MAXW = CY - 190, 0.16, 760  # upper half of the ring stays emptiest until the end


def watermark(base):
    """Big translucent spaced brand name behind the items, same style as the cup puzzle reels."""
    text, size = " ".join(HANDLE.upper().lstrip("@")), 150
    while True:
        f = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", size)
        l, t, r, b = f.getbbox(text)
        if r - l <= WM_MAXW or size < 40: break
        size -= 4
    m = Image.new("L", (W, H)); ImageDraw.Draw(m).text((CX, WM_Y), text, font=f, fill=255, anchor="mm")
    a = np.array(m).astype(np.float32)[..., None] / 255 * WM_ALPHA
    base[:] = base * (1 - a) + 255 * a


def render(name):
    k = list(THEMES).index(name) + 1
    seed, log, ev, end = pick(k, name)
    sprites = [emoji(c, r) for c, r in zip(THEMES[name].split(), RAD)]
    base = np.zeros((H, W, 3), np.float32)
    im = Image.fromarray(base.astype(np.uint8)); d = ImageDraw.Draw(im)
    f = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 60); f.set_variation_by_name("SemiBold Condensed")
    d.text((CX, 1462), TEXT, font=f, fill=(255, 255, 255), anchor="mm")
    for s in (-1, 1): d.rectangle([CX + s * HW - 5, TOP, CX + s * HW + 5, LIP + 6], fill=(255, 255, 255))
    base = np.array(im).astype(np.float32)
    watermark(base)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); dist = np.hypot(xx - CX, yy - CY)
    m = np.clip(6.5 - np.abs(dist - R), 0, 1) + .45 * np.exp(-((dist - R) / 13) ** 2)
    m[(np.abs(xx - CX) < HW) & (yy < CY)] = 0
    py, px = np.where(m > .01); mv = np.minimum(m[py, px], 1)[:, None]
    ai = ((np.arctan2(py - CY, px - CX) / (2 * np.pi) % 1) * 1023).astype(int)
    lut = np.array([colorsys.hls_to_rgb(i / 1024, .65, .95) for i in range(1024)], np.float32) * 255
    dur = len(log) / FPS
    MEDIA.mkdir(exist_ok=True); out = HERE / f"_silent_{name}.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-threads", "2", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    # progress slots: four each side of the tube, "?" until that form first appears
    sx = [62 + 98 * i for i in range(4)] + [724 + 98 * i for i in range(4)]; sy = 300
    mini = [emoji(c, 34) for c in THEMES[name].split()]
    first = {0: 0.0}
    for e in ev:
        if e[1] == 1: first.setdefault(int(e[2]), e[0])
    qf = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 54); qf.set_variation_by_name("Bold Condensed")
    def slot_img(level, shown):
        im = Image.new("RGB", (92, 92)); dd = ImageDraw.Draw(im); last = level == N - 1
        dd.ellipse([3, 3, 88, 88], outline=(255, 200, 60) if last else (95, 95, 95), width=4 if last else 3)
        if not shown: dd.text((46, 47), "?", font=qf, fill=(255, 200, 60) if last else (120, 120, 120), anchor="mm")
        return np.array(im).astype(np.float32)
    slots = [(slot_img(i, False), slot_img(i, True)) for i in range(N)]
    nearf = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 120); nearf.set_variation_by_name("Bold Condensed")
    ni = Image.new("L", (W, 170)); ImageDraw.Draw(ni).text((W / 2, 85), "SO CLOSE!", font=nearf, fill=255, anchor="mm")
    near = np.array(ni).astype(np.float32)[..., None] / 255
    cover_f = int((first[4] + .5) * FPS)
    merges = [e for e in ev if e[1] == 1]; off = k * 100
    for fi in range(len(log)):
        t = fi / FPS; fr = base.copy()
        fr[py, px] = fr[py, px] * (1 - mv) + lut[(ai + off + int(t * 130)) % 1024] * mv
        for i in sorted(np.where(log[fi, :, 4] >= 0)[0], key=lambda i: log[fi, i, 4]):
            x, y, a, age, L = log[fi, i]; L = int(L)
            g = min(1, age / .28); sc = 1 if L == 0 else .7 + .3 * (1 + 2.7 * (g - 1) ** 3 + 1.7 * (g - 1) ** 2)
            stamp(fr, sprites[L], x, y, a, sc, 0 if L == 0 else max(0, .8 - age / .25))
        for tt, _, L, x, y in merges:
            g = (t - tt) / (.55 + .05 * L)
            if 0 <= g < 1:
                n = 4 if L == N - 1 else 1; col = lut[int(L * 1024 / N + off) % 1024]
                for q in range(n):
                    rr = RAD[int(L)] * (.8 + .9 * (1 - (1 - g) ** 3) + .18 * q); ext = int(rr) + 8
                    x0, y0, x1, y1 = max(0, int(x) - ext), max(0, int(y) - ext), min(W, int(x) + ext), min(H, int(y) + ext)
                    if x1 <= x0 or y1 <= y0: continue
                    mk = np.zeros((y1 - y0, x1 - x0), np.uint8)
                    cv2.circle(mk, (int(x) - x0, int(y) - y0), int(rr), 255, 4, cv2.LINE_AA)
                    fr[y0:y1, x0:x1] += mk[..., None] / 255 * col * (1 - g)
        for i in range(N):
            shown = t >= first.get(i, 1e9)
            fr[sy - 46:sy + 46, sx[i] - 46:sx[i] + 46] = slots[i][int(shown)]
            if shown: stamp(fr, mini[i], sx[i], sy, 0, 1 + .35 * max(0, 1 - (t - first[i]) / .35) * (i > 0), 0)
        if end is None and fi >= len(log) - int(FREEZE * FPS):
            fr *= .45; fr[CY_I - 85:CY_I + 85] = fr[CY_I - 85:CY_I + 85] * (1 - near) + np.array([255, 200, 60], np.float32) * near
        if fi == cover_f: Image.fromarray(np.clip(fr, 0, 255).astype(np.uint8)).save(HERE / f"_cover_{name}.jpg", quality=92)
        p.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close(); rc = p.wait(); assert rc == 0
    print(name, "seed", seed, "final form", end, "length %.1fs" % dur, flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "sheet":
        sh = np.zeros((H, W, 3), np.float32)
        for a, s in enumerate(THEMES.values()):
            assert len(s.split()) == N
            for b, c in enumerate(s.split()): stamp(sh, emoji(c, 55), 80 + b * 130, 100 + a * 185, 0, 1)
        Image.fromarray(sh.astype(np.uint8)).resize((720, 1280)).save(sys.argv[2])
    elif cmd == "sim":
        ends = np.array([simulate(s, RAD, FAST, SLOW, 34)[2] for s in range(1, 201)]); print(sorted(np.round(ends[ends > 0], 1)))
    else:
        for n in sys.argv[2:] or THEMES: render(n)
