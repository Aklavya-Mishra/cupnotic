"""Checks every queued (not yet posted) merge reel before it ships.

  python -m unittest tests.test_merge_media      (needs ffmpeg/ffprobe on PATH)

Per reel: video and cover exist, 1080x1920 H.264 + AAC audio, 24-31 s long, and the
"C U P N O T I C" watermark is drawn in the upper half of the ring on an early frame.
"""
import json
import subprocess
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1920
CY = 900
WM_Y = CY - 190  # keep in step with merge_reels/merge_reel.py
WM_GRAY = 0.16 * 255  # watermark brightness on the black background


def queued_merges():
    queue = json.loads((ROOT / "merges.json").read_text(encoding="utf-8"))
    state = ROOT / "posted_merges.json"
    done = {e["id"] for e in json.loads(state.read_text(encoding="utf-8"))} if state.exists() else set()
    return [m for m in queue if m["id"] not in done]


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,codec_name,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def frame(path, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W)


class MergeMedia(unittest.TestCase):
    def test_queue_not_empty(self):
        self.assertTrue(queued_merges(), "no queued merge reels")

    def test_each_queued_reel(self):
        for m in queued_merges():
            with self.subTest(reel=m["id"]):
                video, cover = ROOT / m["video"], ROOT / m["cover"]
                self.assertTrue(video.exists(), f"missing {m['video']}")
                self.assertTrue(cover.exists(), f"missing {m['cover']}")

                info = probe(video)
                streams = {s["codec_type"]: s for s in info["streams"]}
                self.assertEqual(streams["video"]["codec_name"], "h264")
                self.assertEqual((streams["video"]["width"], streams["video"]["height"]), (W, H))
                self.assertEqual(streams.get("audio", {}).get("codec_name"), "aac", "no AAC audio")
                self.assertTrue(24 <= float(info["format"]["duration"]) <= 31, info["format"]["duration"])

                # watermark: a band of dim gray letter pixels around WM_Y, across the middle of the ring
                band = frame(video, 1.0)[WM_Y - 50:WM_Y + 50, 180:900].astype(float)
                letters = (band > WM_GRAY * 0.6) & (band < WM_GRAY * 1.6)
                self.assertGreater(letters.mean(), 0.04, "watermark not found")


if __name__ == "__main__":
    unittest.main()
