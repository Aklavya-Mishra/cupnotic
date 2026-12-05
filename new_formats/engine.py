"""Shared 2D ball engine, drawing and audio helpers for the new reel formats.

Balls collide with each other, with capsule segments (walls, pegs, spinning blades)
and optionally with a ring that has a gap. Python drives game logic per frame;
numba does the physics.
"""
import math, subprocess, wave, sys
from pathlib import Path
import numpy as np, cv2
from numba import njit
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
OUT = HERE / "out"
W, H, FPS, SR = 1080, 1920, 60, 44100
FONT = "C:/Windows/Fonts/bahnschrift.ttf"
EMOJI = "C:/Windows/Fonts/seguiemj.ttf"

# ---------------------------------------------------------------- physics

@njit(cache=True)
def step(x, y, vx, vy, r, alive, seg, segv, ring, g, dt, rest, sub, ev, pairs):
    """Advance `sub` substeps. seg rows: x1,y1,x2,y2,thick. segv rows: px,py,omega (surface motion).
    ring: cx,cy,R,gap_center,gap_half,active(0/1).  ev rows written: kind(0 ball,1 seg,2 ring), i, k, speed.
    Returns (n_events, n_pairs); pairs holds touching ball pairs after the last substep."""
    n = len(x); K = seg.shape[0]; ne = 0; npair = 0
    for s in range(sub):
        for i in range(n):
            if not alive[i]: continue
            vy[i] += g * dt
            x[i] += vx[i] * dt; y[i] += vy[i] * dt
        # segments
        for i in range(n):
            if not alive[i]: continue
            for k in range(K):
                ax = seg[k, 0]; ay = seg[k, 1]; bx = seg[k, 2]; by = seg[k, 3]; th = seg[k, 4]
                ex = bx - ax; ey = by - ay; L2 = ex * ex + ey * ey
                t = 0.0
                if L2 > 1e-9:
                    t = ((x[i] - ax) * ex + (y[i] - ay) * ey) / L2
                    if t < 0: t = 0.0
                    if t > 1: t = 1.0
                qx = ax + t * ex; qy = ay + t * ey
                dx = x[i] - qx; dy = y[i] - qy; rr = r[i] + th
                if abs(dx) > rr or abs(dy) > rr: continue
                d = math.sqrt(dx * dx + dy * dy)
                if d >= rr or d < 1e-9: continue
                nx = dx / d; ny = dy / d
                x[i] += nx * (rr - d); y[i] += ny * (rr - d)
                om = segv[k, 2]
                svx = -om * (qy - segv[k, 1]); svy = om * (qx - segv[k, 0])
                rvx = vx[i] - svx; rvy = vy[i] - svy
                vn = rvx * nx + rvy * ny
                if vn < 0:
                    vx[i] -= (1 + rest) * vn * nx; vy[i] -= (1 + rest) * vn * ny
                    if -vn > 60 and ne < ev.shape[0]:
                        ev[ne, 0] = 1; ev[ne, 1] = i; ev[ne, 2] = k; ev[ne, 3] = -vn; ne += 1
        # ring with gap (balls kept inside unless they pass the gap)
        if ring[5] > 0:
            cx = ring[0]; cy = ring[1]; R = ring[2]
            for i in range(n):
                if not alive[i]: continue
                dx = x[i] - cx; dy = y[i] - cy; d = math.sqrt(dx * dx + dy * dy)
                if d < R - r[i] or d > R + r[i] * 0.2 or d < 1e-9: continue
                a = math.atan2(dy, dx) - ring[3]
                a = (a + math.pi) % (2 * math.pi) - math.pi
                if abs(a) < ring[4] - r[i] / R: continue  # inside the gap: free to leave
                if abs(a) < ring[4]: continue  # gap ends are handled as segments by the caller
                nx = dx / d; ny = dy / d
                x[i] -= nx * (d - (R - r[i])); y[i] -= ny * (d - (R - r[i]))
                vn = vx[i] * nx + vy[i] * ny
                if vn > 0:
                    vx[i] -= (1 + rest) * vn * nx; vy[i] -= (1 + rest) * vn * ny
                    if vn > 60 and ne < ev.shape[0]:
                        ev[ne, 0] = 2; ev[ne, 1] = i; ev[ne, 2] = 0; ev[ne, 3] = vn; ne += 1
        # ball-ball
        for i in range(n):
            if not alive[i]: continue
            for j in range(i + 1, n):
                if not alive[j]: continue
                dx = x[j] - x[i]; dy = y[j] - y[i]; rr = r[i] + r[j]
                if abs(dx) > rr or abs(dy) > rr: continue
                d2 = dx * dx + dy * dy
                if d2 >= rr * rr: continue
                d = math.sqrt(d2) + 1e-9
                nx = dx / d; ny = dy / d
                mi = r[i] * r[i]; mj = r[j] * r[j]; k = (rr - d)
                x[i] -= nx * k * mj / (mi + mj); y[i] -= ny * k * mj / (mi + mj)
                x[j] += nx * k * mi / (mi + mj); y[j] += ny * k * mi / (mi + mj)
                vn = (vx[j] - vx[i]) * nx + (vy[j] - vy[i]) * ny
                if vn < 0:
                    J = -(1 + rest) * vn * mi * mj / (mi + mj)
                    vx[i] -= J * nx / mi; vy[i] -= J * ny / mi; vx[j] += J * nx / mj; vy[j] += J * ny / mj
                    if -vn > 120 and ne < ev.shape[0]:
                        ev[ne, 0] = 0; ev[ne, 1] = i; ev[ne, 2] = j; ev[ne, 3] = -vn; ne += 1
                if s == sub - 1 and npair < pairs.shape[0]:
                    pairs[npair, 0] = i; pairs[npair, 1] = j; npair += 1
    return ne, npair


class World:
    """Fixed-capacity ball store plus segments; call tick() once per video frame."""
    def __init__(self, cap, g=900.0, rest=0.9, sub=8):
        self.x = np.zeros(cap); self.y = np.zeros(cap); self.vx = np.zeros(cap); self.vy = np.zeros(cap)
        self.r = np.ones(cap); self.alive = np.zeros(cap, np.bool_)
        self.g, self.rest, self.sub = g, rest, sub
        self.seg = np.zeros((0, 5)); self.segv = np.zeros((0, 3)); self.ring = np.zeros(6)
        self.ev = np.zeros((4000, 4)); self.pairs = np.zeros((20000, 2), np.int64)
        self.t = 0.0

    def add(self, x, y, vx, vy, r):
        free = np.where(~self.alive)[0]
        if not len(free): return -1
        i = free[0]
        self.x[i], self.y[i], self.vx[i], self.vy[i], self.r[i] = x, y, vx, vy, r; self.alive[i] = True
        return i

    def set_segments(self, segs, motion=None):
        self.seg = np.array(segs, float).reshape(-1, 5)
        self.segv = np.array(motion, float).reshape(-1, 3) if motion is not None else np.zeros((len(self.seg), 3))

    def tick(self):
        ne, npair = step(self.x, self.y, self.vx, self.vy, self.r, self.alive, self.seg, self.segv, self.ring,
                         self.g, 1.0 / FPS / self.sub, self.rest, self.sub, self.ev, self.pairs)
        self.t += 1.0 / FPS
        return self.ev[:ne].copy(), self.pairs[:npair].copy()

# ---------------------------------------------------------------- drawing

_fonts = {}
def font(size, var="Bold Condensed"):
    k = (size, var)
    if k not in _fonts:
        f = ImageFont.truetype(FONT, size); f.set_variation_by_name(var); _fonts[k] = f
    return _fonts[k]

def text_layer(items, size=(W, H)):
    """items: (xy, text, size, fill rgb, anchor[, var, stroke]). Returns float RGBA layer premultiplied."""
    im = Image.new("RGBA", size, (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for it in items:
        xy, txt, sz, fill, anchor = it[:5]
        var = it[5] if len(it) > 5 else "Bold Condensed"; stroke = it[6] if len(it) > 6 else 0
        d.text(xy, txt, font=font(sz, var), fill=tuple(fill) + (255,), anchor=anchor,
               stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
    return np.array(im).astype(np.float32)

def over(fr, layer, x0=0, y0=0, alpha=1.0):
    h, w = layer.shape[:2]
    x1, y1 = min(W, x0 + w), min(H, y0 + h); xa, ya = max(0, x0), max(0, y0)
    if x1 <= xa or y1 <= ya: return
    L = layer[ya - y0:y1 - y0, xa - x0:x1 - x0]
    a = L[..., 3:] / 255 * alpha
    roi = fr[ya:y1, xa:x1]; roi[:] = roi * (1 - a) + L[..., :3] * a

def text_img(txt, sz, fill=(255, 255, 255), var="Bold Condensed", stroke=0, pad=12):
    f = font(sz, var); b = f.getbbox(txt, stroke_width=stroke)
    w, h = b[2] - b[0] + 2 * pad, b[3] - b[1] + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - b[0], pad - b[1]), txt, font=f, fill=tuple(fill) + (255,), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
    return np.array(im).astype(np.float32)

def put_text(fr, txt, cx, cy, sz, fill=(255, 255, 255), var="Bold Condensed", stroke=0, alpha=1.0, scale=1.0):
    t = text_img(txt, sz if scale == 1 else max(8, int(sz * scale)), fill, var, stroke)
    over(fr, t, int(cx - t.shape[1] / 2), int(cy - t.shape[0] / 2), alpha)

_emo = {}
def emoji(ch, r):
    k = (ch, int(r))
    if k not in _emo:
        f = ImageFont.truetype(EMOJI, 300)
        im = Image.new("RGBA", (500, 500)); ImageDraw.Draw(im).text((60, 60), ch, font=f, embedded_color=True)
        im = im.crop(im.getbbox())
        s = 2 * r / (0.55 * max(im.size) + 0.45 * math.hypot(*im.size))
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
        _emo[k] = np.array(im).astype(np.float32)
    return _emo[k]

def stamp(fr, sp, x, y, ang=0.0, sc=1.0):
    h, w = sp.shape[:2]; ext = int(math.hypot(w, h) * sc / 2) + 3
    x0, y0 = max(0, int(x) - ext), max(0, int(y) - ext); x1, y1 = min(W, int(x) + ext), min(H, int(y) + ext)
    if x1 <= x0 or y1 <= y0: return
    c, s = math.cos(ang) * sc, math.sin(ang) * sc
    m = np.array([[c, -s, x - x0 - c * w / 2 + s * h / 2], [s, c, y - y0 - s * w / 2 - c * h / 2]])
    o = cv2.warpAffine(sp, m, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
    al = o[..., 3:] / 255
    roi = fr[y0:y1, x0:x1]; roi[:] = roi * (1 - al) + o[..., :3] * al

_balls = {}
def ball_sprite(col, r):
    """Shaded glossy ball, premultiplied-free RGBA float."""
    k = (tuple(int(c) for c in col), int(round(r * 2)))
    if k not in _balls:
        rr = k[1] / 2; n = int(rr * 2 + 4); c = n / 2
        yy, xx = np.mgrid[0:n, 0:n] + .5
        d = np.hypot(xx - c, yy - c)
        a = np.clip(rr - d + .5, 0, 1)
        hl = np.exp(-((xx - c + rr * .35) ** 2 + (yy - c + rr * .38) ** 2) / (2 * (rr * .32) ** 2))
        shade = .78 + .32 * np.clip(1 - d / max(rr, 1), 0, 1) ** .5
        rgb = np.array(col, np.float32)[None, None] * shade[..., None] + 255 * .55 * hl[..., None]
        rim = np.clip(1 - np.abs(d - rr + 1.2) / 1.2, 0, 1)[..., None]
        rgb = rgb * (1 - .35 * rim)
        _balls[k] = np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.float32)
    return _balls[k]

def draw_ball(fr, x, y, r, col):
    sp = ball_sprite(col, r); h = sp.shape[0]
    over(fr, sp, int(round(x - h / 2)), int(round(y - h / 2)))

def glow_line(fr, p, q, col, th, glow=10):
    m = np.zeros((H, W), np.uint8)
    cv2.line(m, (int(p[0]), int(p[1])), (int(q[0]), int(q[1])), 255, int(th), cv2.LINE_AA)
    a = m.astype(np.float32)[..., None] / 255
    fr[:] = fr * (1 - a) + np.array(col, np.float32) * a

class Writer:
    def __init__(self, path):
        self.path = Path(path); OUT.mkdir(exist_ok=True)
        self.p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", str(self.path)],
            stdin=subprocess.PIPE)
        self.n = 0
    def write(self, fr):
        self.p.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes()); self.n += 1
    def close(self):
        self.p.stdin.close(); assert self.p.wait() == 0

def save_cover(fr, path):
    Image.fromarray(np.clip(fr, 0, 255).astype(np.uint8)).save(path, quality=92)

# ---------------------------------------------------------------- audio

rng = np.random.default_rng(3)
def tt(d): return np.arange(int(d * SR)) / SR
def env(d, a=.005, r=.05):
    q = tt(d); return np.minimum(1, q / a) * np.minimum(1, np.maximum(d - q, 0) / r)
def curve(pts, d): return np.interp(tt(d) / d, np.linspace(0, 1, len(pts)), pts)
def osc(f, kind="sin"):
    p = np.cumsum(f) / SR
    return {"sin": np.sin(2 * np.pi * p), "sq": np.sign(np.sin(2 * np.pi * p)) * .5, "saw": 2 * (p % 1) - 1,
            "tri": 2 * np.abs(2 * (p % 1) - 1) - 1}[kind]
def tone(pts, d, kind="sin", r=.05): return osc(curve(pts, d), kind) * env(d, r=r)
def pluck(f, d=.25, bright=3):
    q = tt(d); o = np.zeros(len(q))
    for h in range(1, 6): o += np.sin(2 * np.pi * f * h * q) * np.exp(-q * (6 + h * bright)) / h
    return o * env(d, .002, .02)
def bell(f, d): q = tt(d); return np.exp(-q * 5 / d) * (np.sin(2*np.pi*f*q) + .5*np.sin(2*np.pi*2.76*f*q) + .3*np.sin(2*np.pi*5.4*f*q))
def noise(d, lo, hi):
    n = max(int(d * SR), 16); X = np.fft.rfft(rng.standard_normal(n)); fr = np.fft.rfftfreq(n, 1 / SR)
    X[(fr < lo) | (fr > hi)] = 0; x = np.fft.irfft(X, n); return x / (np.abs(x).max() + 1e-9) * env(d)
def pop(f=500, d=.08): q = tt(d); return osc(f * np.exp(-q * 18) + 80) * np.exp(-q * 35)
def tick(f=2400): q = tt(.03); return np.sin(2 * np.pi * f * q) * np.exp(-q * 160)
def seq(*xs, gap=.02):
    out = []
    for x in xs: out += [x, np.zeros(int(gap * SR))]
    return np.concatenate(out)
def norm(x, peak=1.0): return x * peak / (np.abs(x).max() + 1e-9)

class Track:
    def __init__(self, dur): self.a = np.zeros(int(dur * SR) + SR)
    def add(self, t, s, gain=1.0):
        i = int(t * SR)
        if i >= len(self.a) or i < 0: return
        s = s[:len(self.a) - i]; self.a[i:i + len(s)] += s * gain
    def write(self, path, dur):
        a = self.a[:int(dur * SR)]
        a = np.tanh(a * 1.3); f = int(.08 * SR); a[-f:] *= np.linspace(1, 0, f)
        a *= .85 / (np.abs(a).max() + 1e-9)
        with wave.open(str(path), "wb") as wv:
            wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(SR); wv.writeframes((a * 32767).astype(np.int16).tobytes())

def mux(silent, wav, out):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
    Path(silent).unlink(); Path(wav).unlink()

def hsv(h, s=.75, v=1.0):
    import colorsys
    return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))
