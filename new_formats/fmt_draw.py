"""Draw clip: a short slot-machine reveal of yesterday's lucky-draw winner, to go in front of the new reel.
Reads a record from scripts/draw.py. No winner -> a "no correct answers" or "no eligible entries" card. The prize is flat: no rollover.
Everything sits inside Instagram's safe zone (y 250-1500, clear of the right-hand buttons).
usage: python fmt_draw.py clip DRAW.json [--show-name]   (names are partly hidden; --show-name shows the
                                                         winner in full, only with their OK)
       python fmt_draw.py merge CLIP.mp4 REEL.mp4 OUT.mp4"""
import sys, json, math, subprocess
from pathlib import Path
import numpy as np, cv2
from engine import *

GOLD, PINK, WHITE, DIM = (255, 210, 90), (255, 90, 140), (255, 255, 255), (120, 120, 140)
ROW, CY = 118, 960                      # slot row height, centre line of the slot window
SPIN0, SPIN1, DUR = .35, 3.0, 5.0       # spin start, landing, clip length
VIS = 3                                 # rows visible above/below the centre

def ease(g): return 1 - (1 - g) ** 4

def mask(u):
    """Partly hidden username: leading/trailing . and _ kept, then first 3 + *** + last 3 of the rest."""
    core = u.strip("._"); lead = u[:len(u) - len(u.lstrip("._"))]; trail = u[len(u.rstrip("._")):]
    if not core: return u[:1] + "***"
    k = 3 if len(core) >= 8 else (2 if len(core) >= 5 else 1)
    return lead + core[:k] + "***" + (core[-k:] if len(core) > 2 * k else "") + trail

def clip(rec_path, show_name=False):
    rec = json.loads(Path(rec_path).read_text(encoding="utf-8"))
    names, win, prize = rec["entrants"], rec["winner"], rec["prize"]
    shown = lambda u: u if (show_name and u == win) else mask(u)   # only the winner, only with consent
    name = f"draw_{rec['date']}_{rec['reel']}"
    bg = np.zeros((H, W, 3), np.float32); bg[:] = (14, 12, 22)
    yy = np.arange(H)[:, None, None]; bg += np.exp(-((yy - CY) / 520) ** 2) * np.array((30, 18, 50), np.float32)
    trophy = emoji("🏆", 70)
    vid = OUT / f"_silent_{name}.mp4"; wr = Writer(vid); tr = Track(DUR + 1)
    rs = np.random.default_rng(7)
    conf = [(rs.uniform(-900, 900), rs.uniform(-1700, -500), rs.uniform(0, 6.3), hsv(rs.uniform())) for _ in range(140)]

    if win:
        # reel strip: the list repeated, landing on the winner after several loops
        strip = [names[(k) % len(names)] for k in range(len(names) * max(3, math.ceil(30 / len(names))))]
        land = len(strip) + names.index(win)
        strip += names * 2
        n_rows_spun = land
    for fi in range(int(DUR * FPS)):
        t = fi / FPS; fr = bg.copy()
        stamp(fr, trophy, 540, 300, 0, min(1, .3 + t * 4))
        put_text(fr, "YESTERDAY'S DRAW", 540, 410, 92, WHITE, stroke=6, scale=min(1, .4 + t * 4))
        if not win:
            g = max(0, t - .4)
            n_ok = rec.get("correct", 0)
            if n_ok:  # people answered right but none qualified (did not follow)
                put_text(fr, "NO ELIGIBLE ENTRIES", 540, 760, 84, PINK, stroke=6, alpha=min(1, g * 3))
                put_text(fr, f"{n_ok} correct answer{'s' if n_ok > 1 else ''}, none following", 540, 860, 54, WHITE,
                         stroke=4, alpha=min(1, g * 3))
            else:
                put_text(fr, "NO CORRECT ANSWERS", 540, 820, 84, PINK, stroke=6, alpha=min(1, g * 3))
            put_text(fr, f"TODAY'S PRIZE: ₹{prize}", 540, 980, 100, GOLD, stroke=7, scale=min(1, .4 + max(0, g - .5) * 4))
            put_text(fr, "Answer today's puzzle right to enter", 540, 1110, 58, WHITE, stroke=4, alpha=min(1, max(0, g - 1) * 3))
            wr.write(fr); continue
        put_text(fr, f"{len(names)} ENTR{'IES' if len(names) > 1 else 'Y'}  •  ₹{prize}", 540, 500, 54, GOLD, "SemiBold Condensed", stroke=4)
        # slot window
        g = min(1, max(0, (t - SPIN0) / (SPIN1 - SPIN0)))
        pos = ease(g) * n_rows_spun
        cv2.rectangle(fr, (90, CY - ROW // 2 - 8), (990, CY + ROW // 2 + 8), (40, 30, 60), -1)
        base = int(pos)
        for k in range(base - VIS - 1, base + VIS + 2):
            if not 0 <= k < len(strip): continue
            y = CY + (k - pos) * ROW
            d = abs(y - CY) / (ROW * (VIS + .5))
            if d >= 1: continue
            centre = abs(y - CY) < ROW / 2
            col = GOLD if (centre and t >= SPIN1) else WHITE
            fade = 1 if centre else max(0, 1 - max(0, t - SPIN1) / .3)   # losers fade out after landing
            if fade > 0:
                put_text(fr, "@" + (shown(strip[k]) if t >= SPIN1 else mask(strip[k])), 540, y, 74 if centre else 60, col, stroke=4, alpha=(1 - d) ** 1.5 * fade)
        landed = t >= SPIN1
        bcol = GOLD if landed and int((t - SPIN1) * 8) % 2 == 0 else (150, 120, 220)
        cv2.rectangle(fr, (90, CY - ROW // 2 - 8), (990, CY + ROW // 2 + 8), bcol, 6, cv2.LINE_AA)
        if landed:
            h = t - SPIN1
            put_text(fr, f"WON ₹{prize}!", 540, 1180, 120, GOLD, stroke=8, scale=min(1, .4 + h * 5))
            put_text(fr, "Answer right to enter today's draw", 540, 1300, 56, WHITE, stroke=4, alpha=min(1, max(0, h - .3) * 3))
            for x0, vy0, ph, c in conf:   # confetti burst from the slot window
                x = 540 + x0 * h; y = CY + vy0 * h + 1400 * h * h
                if 0 < y < H and 0 < x < W:
                    cv2.circle(fr, (int(x), int(y)), 7, c, -1, cv2.LINE_AA)
        put_text(fr, f"draw code {rec['code'][:10]}  •  {rec['commenters']} commenters", 540, 1450, 32, DIM, "SemiBold")
        wr.write(fr)
    wr.close()
    if win:   # a tick each time a name crosses the centre, then a fanfare
        last = 0
        for fi in range(int(SPIN0 * FPS), int(SPIN1 * FPS) + 1):
            g = (fi / FPS - SPIN0) / (SPIN1 - SPIN0); p = int(ease(min(1, g)) * n_rows_spun)
            if p != last: tr.add(fi / FPS, tick(2600), .45); last = p
        tr.add(SPIN1, seq(*[bell(f, .16) for f in (523, 659, 784, 1047)], gap=0), 1)
        tr.add(SPIN1 + .7, bell(1047, 1.2), .7)
    else:
        tr.add(.5, seq(*[bell(f, .2) for f in (784, 659, 523)], gap=0), .9)
    wav = OUT / f"_{name}.wav"; tr.write(wav, DUR)
    mux(vid, wav, OUT / f"{name}.mp4")
    print(OUT / f"{name}.mp4")

def has_audio(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())

def merge(a, b, out):
    """Clip then reel, re-encoded to one stream (1080x1920, 30 fps, AAC 44.1 kHz)."""
    ins, parts = [], []
    for k, p in enumerate((a, b)):
        ins += ["-i", str(p)]
    fc = ""
    for k, p in enumerate((a, b)):
        fc += f"[{k}:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1[v{k}];"
        if has_audio(p):
            fc += f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo[a{k}];"
        else:
            dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                 capture_output=True, text=True).stdout.strip()
            fc += f"anullsrc=r=44100:cl=stereo,atrim=0:{dur}[a{k}];"
    fc += "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True)
    print(out)

if __name__ == "__main__":
    a = sys.argv
    if a[1] == "clip": clip(a[2], show_name="--show-name" in a[3:])
    elif a[1] == "merge": merge(a[2], a[3], a[4])
