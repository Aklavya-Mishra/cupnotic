"""Contact sheet of a reel: python sheet.py VIDEO OUT.png t1 t2 ..."""
import sys, subprocess, numpy as np, cv2
v, out, ts = sys.argv[1], sys.argv[2], [float(t) for t in sys.argv[3:]]
ims = []
for t in ts:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", v, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    im = np.frombuffer(raw, np.uint8).reshape(1920, 1080, 3)
    ims.append(cv2.resize(im, (405, 720)))
cv2.imwrite(out, np.hstack(ims))
