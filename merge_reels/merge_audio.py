"""Add one funny merge-sound set per theme to the silent renders. Every sound is synthesised here."""
import sys, subprocess, wave, os
import numpy as np
from merge_reel import THEMES, HERE, MEDIA, SR, FPS, N, pick
rng = np.random.default_rng(7)

def tt(d): return np.arange(int(d * SR)) / SR
def env(d, a=.008, r=.05):
    q = tt(d); return np.minimum(1, q / a) * np.minimum(1, (d - q) / r)
def curve(pts, d): return np.interp(tt(d) / d, np.linspace(0, 1, len(pts)), pts)
def osc(f, kind="sin"):
    p = np.cumsum(f) / SR
    return {"sin": np.sin(2 * np.pi * p), "sq": np.sign(np.sin(2 * np.pi * p)) * .5, "saw": 2 * (p % 1) - 1}[kind]
def tone(pts, d, kind="sin", r=.05): return osc(curve(pts, d), kind) * env(d, r=r)
def voice(f, F1, F2, d, rough=0, rate=30):
    """Vocal-tract style sound: pitch curve plus two moving mouth resonances."""
    f, F1, F2 = curve(f, d), curve(F1, d), curve(F2, d); p = np.cumsum(f) / SR; o = np.zeros(len(p))
    for h in range(1, 36):
        hf = h * f; g = np.exp(-((hf - F1) / 170) ** 2) + .7 * np.exp(-((hf - F2) / 260) ** 2) + .08 / h
        o += g * (hf < 12000) * np.sin(2 * np.pi * h * p)
    if rough: o *= 1 - rough * (.5 + .5 * np.sin(2 * np.pi * rate * tt(d)))
    return o * env(d, .015, .07)
def noise(d, lo, hi):
    n = int(d * SR); X = np.fft.rfft(rng.standard_normal(n)); fr = np.fft.rfftfreq(n, 1 / SR)
    X[(fr < lo) | (fr > hi)] = 0; x = np.fft.irfft(X, n); return x / (np.abs(x).max() + 1e-9) * env(d)
def seq(*xs, gap=.02):
    out = []
    for x in xs: out += [x, np.zeros(int(gap * SR))]
    return np.concatenate(out)
def mix(*xs):
    o = np.zeros(max(map(len, xs)))
    for x in xs: o[:len(x)] += x
    return o
def boing(f, d=.4, wob=18):
    q = tt(d); return osc(f * (1 + .35 * np.sin(2 * np.pi * wob * q) * np.exp(-q * 5) + .5 * q / d)) * np.exp(-q * 4) * env(d)
def bubble(f, d=.12): return tone([f, f * 2.4], d)
def pop(f=500, d=.08): q = tt(d); return osc(f * np.exp(-q * 18) + 80) * np.exp(-q * 35)
def honk(f, d): return mix(tone([f, f], d, "saw"), tone([f * 1.26] * 2, d, "saw")) * .6
def bell(f, d): q = tt(d); return np.exp(-q * 5 / d) * (np.sin(2*np.pi*f*q) + .5*np.sin(2*np.pi*2.76*f*q) + .3*np.sin(2*np.pi*5.4*f*q))
def siren(a, b, n, d): return np.concatenate([tone([a, b, a], d / n, "sq") for _ in range(n)])
def fart(f, d): q = tt(d); return osc(f * (1 + .2 * np.sin(2*np.pi*9*q)) * (1.2 - .5*q/d), "saw") * (.6 + .4*np.sign(np.sin(2*np.pi*f*.37*q))) * env(d)
def chirp(f, n): return seq(*[tone([f, f * 1.6, f * .9], .07) for _ in range(n)], gap=.03)

# seven sounds per theme, for the form reached by the merge (2nd .. final)
SETS = {
 "animals": [lambda: chirp(1900, 2), lambda: voice([520, 800, 480], [500, 1000, 600], [1800, 1500, 1100], .42),          # squeak, meow
   lambda: seq(voice([150, 190], [400, 500], [1100, 1300], .13, .9, 38), voice([170, 140], [400, 400], [1300, 1000], .2, .9, 38)),           # oink oink
   lambda: voice([900, 1100, 750, 600, 420], [900] * 2, [1900, 1500], .7, .7, 13), lambda: voice([95, 120, 80], [350, 500], [900, 800], .6, .8, 24),  # neigh, snort
   lambda: mix(honk(330, .5) * .5, tone([350, 620, 560, 660], .75, "saw")), lambda: mix(voice([130, 210, 60], [700, 1000, 400], [1400, 1200, 800], .9, .85, 29), noise(.8, 80, 900) * .6)],  # trumpet, whale
 "vehicles": [lambda: seq(bell(2100, .14), bell(2100, .2)), lambda: honk(520, .16), lambda: seq(honk(390, .13), honk(390, .2)),
   lambda: honk(220, .45), lambda: seq(noise(.11, 500, 3000), noise(.11, 500, 3000), mix(tone([620, 640], .4), tone([780, 800], .4))),
   lambda: mix(tone([200, 900, 1500], .8), noise(.8, 800, 5000) * .6), lambda: mix(osc(500 + 300 * np.sin(2 * np.pi * 9 * tt(.85))) * env(.85), tone([200, 1200], .85) * .6)],
 "space": [lambda: tone([1800, 300], .14, "sq"), lambda: seq(*[tone([400 + 200 * i] * 2, .05, "sq") for i in range(4)], gap=.01),
   lambda: osc(500 + 250 * np.sin(2 * np.pi * 7 * tt(.5))) * env(.5), lambda: seq(*[tone([f] * 2, .06, "sq") for f in (900, 1400, 700, 1700, 1100)]),
   lambda: osc(curve([250, 1600], .6) + 120 * np.sin(2 * np.pi * 25 * tt(.6))) * env(.6), lambda: mix(tone([2400, 60], .8, "saw"), noise(.7, 50, 900)),
   lambda: voice([300, 900, 250, 800, 400], [300, 1100, 300], [2200, 900, 2400], .85, .6, 45)],
 "fruits": [lambda: noise(.1, 300, 2200), lambda: boing(330, .28), lambda: mix(noise(.25, 150, 1400), tone([500, 150], .2)),
   lambda: boing(190, .5, 12), lambda: seq(noise(.07, 1500, 8000), noise(.07, 1200, 7000), noise(.12, 900, 6000)),
   lambda: seq(boing(260, .3), boing(390, .4)), lambda: seq(boing(220, .4), voice([180, 260, 150], [900, 400], [1300, 800], .4))],
 "ocean": [lambda: bubble(420), lambda: seq(noise(.04, 2000, 7000), noise(.04, 2000, 7000), noise(.04, 2000, 7000)),
   lambda: seq(*[bubble(f, .09) for f in (350, 480, 640)]), lambda: voice([300, 200, 330], [300, 900, 300], [700, 1400, 700], .45),
   lambda: seq(*[tone([2200, 3300, 1900], .05) for _ in range(7)], gap=.01), lambda: seq(voice([90, 70], [400, 300], [800, 700], .3, .8, 30), noise(.09, 800, 6000), noise(.09, 500, 5000)),
   lambda: seq(*[bell(f, .12) for f in (523, 659, 784, 988, 1175, 1568)], gap=0)],
 "evolution": [lambda: fart(130, .14), lambda: seq(bubble(300), bubble(500, .08)), lambda: tone([1500, 700, 1300], .25, "saw"),
   lambda: chirp(2300, 3), lambda: seq(*[voice([f, f * 1.5], [500, 900], [1100, 1500], .11) for f in (260, 320, 400, 520)]),
   lambda: seq(*[mix(pop(150, .12), voice([110, 90], [400, 300], [800, 700], .12, .6)) for _ in range(4)], gap=.05),
   lambda: seq(*[voice([f, f], [500, 700], [1500, 1200], .13, .9, 60) for f in (110, 165, 98, 220, 130)], gap=.02)],
 "buildings": [lambda: tone([2500, 400], .12, "saw"), lambda: seq(pop(900), pop(700)), lambda: seq(bell(1300, .2), bell(1030, .35)),
   lambda: seq(*[bell(1568, .07) for _ in range(6)], gap=.01), lambda: bell(1760, .5), lambda: mix(noise(.8, 400, 3000), honk(440, .4) * .5),
   lambda: mix(tone([90, 45], .8, r=.5), pop(120, .3), noise(.8, 40, 160) * .5, voice([105, 95], [300, 320], [800, 800], .7) * .6)],
 "egg": [lambda: seq(noise(.03, 1500, 9000), noise(.06, 1000, 8000)), lambda: chirp(2100, 2),
   lambda: seq(*[voice([420, 620, 380], [900, 1100], [1700, 1900], .09) for _ in range(3)]), lambda: seq(voice([330, 360], [350, 350], [750, 750], .18), voice([350, 300], [350, 350], [750, 750], .35)),
   lambda: tone([2600, 1900, 1500], .6, "saw"), lambda: voice([220, 170, 70], [800, 900, 400], [1500, 1200, 800], .8, .8, 33),
   lambda: seq(voice([500, 1000, 450], [900, 1300], [1700, 2000], .35, .6, 25), noise(.06, 1200, 8000), noise(.1, 900, 7000))],
 "riches": [lambda: seq(tone([988] * 2, .06, "sq"), tone([1319] * 2, .16, "sq")), lambda: noise(.18, 1500, 9000) * (np.sin(2 * np.pi * 45 * tt(.18)) > 0),
   lambda: seq(noise(.06, 800, 5000), bell(2093, .35)), lambda: seq(tone([1500] * 2, .08, "sq"), tone([1500] * 2, .08, "sq")), lambda: seq(*[bell(f, .16) for f in (1568, 2093, 2637, 3136)], gap=0),
   lambda: seq(*[tone([f] * 2, .07, "sq") for f in (523, 659, 784, 1047, 1319)], gap=.005), lambda: seq(*[noise(.06, 500, 5000) for _ in range(4)], tone([1400, 250], .45), gap=.03)],
 "desserts": [lambda: pop(800, .1), lambda: seq(*[noise(.05, 1200, 7000) for _ in range(3)]), lambda: seq(voice([260, 280], [900] * 2, [1300] * 2, .12), voice([280, 250], [400] * 2, [900] * 2, .2)),
   lambda: tone([500, 1700], .4), lambda: tone([1700, 300], .55), lambda: voice([75, 110, 60], [400, 600, 350], [900, 1000, 700], .6, .9, 21),
   lambda: mix(tone([1800, 2600, 2300, 2700], .8, "saw"), noise(.8, 2500, 9000) * .5)]}

def norm(x, rms=.16):
    act = x[np.abs(x) > .03 * np.abs(x).max()]
    x = x * rms / (np.sqrt((act ** 2).mean()) + 1e-9); return np.tanh(x * 1.2)

# publishing order; the queue id and the file names come from here
# newer themes reuse an existing sound set
SETS.update(school=SETS["riches"], tech=SETS["space"], bugs=SETS["animals"], fire=SETS["vehicles"])
ORDER = ["animals", "egg", "evolution", "riches", "space", "vehicles", "desserts", "fruits", "ocean", "buildings",
         "school", "tech", "bugs", "fire"]

def build(name):
    k = list(THEMES).index(name) + 1
    _, log, ev, end = pick(k, name); dur = len(log) / FPS; n = int(dur * SR)
    sounds = [norm(f()) for f in SETS[name]]; assert len(sounds) == N - 1
    sfx = np.zeros(n)
    for t, kind, v, *_ in ev:
        i = int(t * SR)
        if kind == 0 or i >= n: continue
        L = int(v); s = sounds[L - 1] * [0, .7, .85, .95, 1, 1.1, 1.2, 1.5][L]
        if L < 3: s = np.interp(np.arange(0, len(s), rng.uniform(.9, 1.12)), np.arange(len(s)), s)  # vary frequent sounds
        s = s[:n - i]; sfx[i:i + len(s)] += s
    if end is None:  # near miss: sad "wah wah" over the freeze
        s = norm(seq(tone([330, 320], .25, "saw"), tone([294, 200], .6, "saw"), gap=.01)); i = int((dur - 1.0) * SR); sfx[i:] *= .25; s = s[:n - i]; sfx[i:i + len(s)] += s
    out = np.tanh(sfx * 1.5); f = int(.1 * SR); out[-f:] *= np.linspace(1, 0, f); out *= .8 / np.abs(out).max()
    wp = HERE / f"_{name}.wav"; vid = HERE / f"_silent_{name}.mp4"; cov = HERE / f"_cover_{name}.jpg"
    with wave.open(str(wp), "wb") as wv: wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(SR); wv.writeframes((out * 32767).astype(np.int16).tobytes())
    rid = f"merge_{501 + ORDER.index(name)}_{name}"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(vid), "-i", str(wp), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(MEDIA / f"{rid}.mp4")], check=True)
    os.replace(cov, MEDIA / f"{rid}_cover.jpg"); wp.unlink(); vid.unlink()
    print(rid, "final", end, "length %.2f" % dur, flush=True)

if __name__ == "__main__":
    for x in sys.argv[1:] or THEMES: build(x)
