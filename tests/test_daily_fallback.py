"""Daily slot: cup puzzles first, then the merge/race/survive queues take turns.

  python -m unittest tests.test_daily_fallback      (no network: every API call is faked)
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import post_instagram as pi  # noqa: E402

ENV = {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "x", "MEDIA_BASE_URL": "https://example.test"}


class Stdout(io.StringIO):
    def reconfigure(self, **_):
        pass


class DailyFallback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        midday = {k: (self.root / f"{k}.json", self.root / f"posted_{k}.json") for k in pi.MIDDAY}
        for name, value in dict(ROOT=self.root, QUEUE=self.root / "posts.json", STATE=self.root / "posted.json",
                                TRIAL_STATE=self.root / "posted_trials.json", MIDDAY=midday).items():
            p = mock.patch.object(pi, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.now = datetime(2027, 1, 20, 13, 47, tzinfo=timezone.utc)
        self.account = []  # newest first, like the API
        self.comments = []

    def queue(self, name, ids, posted=()):
        (self.root / f"{name}.json").write_text(json.dumps(
            [{"id": i, "video": f"{i}.mp4", "cover": f"{i}.jpg", "caption": i} for i in ids]))
        if posted:
            state = "posted.json" if name == "posts" else f"posted_{name}.json"
            (self.root / state).write_text(json.dumps(
                [{"id": i, "media_id": f"old_{i}", "posted_at": at} for i, at in posted]))

    def publish(self, post, *_, **__):
        mid = f"m_{post['id']}"
        self.account.insert(0, {"id": mid, "timestamp": self.now.strftime("%Y-%m-%dT%H:%M:%S+0000")})
        return mid, None

    def run_main(self, *argv):
        test = self

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return test.now.astimezone(tz)

        before, out = len(self.account), Stdout()
        with mock.patch.object(pi, "publish", self.publish), \
                mock.patch.object(pi, "engage", lambda *a: self.comments.append(a[-1])), \
                mock.patch.object(pi, "check", lambda _: {"data": self.account}), \
                mock.patch.object(pi.requests, "get"), mock.patch.object(pi, "datetime", Clock), \
                mock.patch.dict(os.environ, ENV), mock.patch.object(sys, "argv", ["post", *argv]), \
                contextlib.redirect_stdout(out):
            pi.main()
        self.out = out.getvalue()
        return self.account[0]["id"][2:] if len(self.account) > before else None

    def days(self, n):
        got = []
        for _ in range(n):
            got.append(self.run_main())
            self.now += timedelta(days=1)
        return got

    def test_cups_first_then_turns_until_all_are_empty(self):
        self.queue("posts", ["cup1", "cup2"])
        self.queue("merge", ["m1", "m2", "m3"], [("m1", "2026-12-07T07:02:17+00:00")])
        self.queue("race", ["r1", "r2"], [("r1", "2026-12-08T07:02:32+00:00")])
        self.queue("survive", ["s1", "s2"])
        self.assertEqual(self.days(7), ["cup1", "cup2", "s1", "m2", "r2", "s2", "m3"])
        with self.assertRaises(SystemExit):
            self.run_main()
        self.assertEqual(self.comments[2:5], [pi.SURVIVE_COMMENT, pi.MERGE_COMMENT, pi.RACE_COMMENT])

    def test_late_trigger_same_day_does_not_double_post(self):
        self.queue("posts", [])
        self.queue("survive", ["s1", "s2"])
        self.assertEqual(self.run_main(), "s1")
        self.now += timedelta(hours=4)
        self.assertIsNone(self.run_main())
        self.assertIn("SKIP", self.out)
        self.queue("posts", ["new_cup"])  # cups refilled the same evening
        self.assertIsNone(self.run_main())
        self.now += timedelta(hours=20)
        self.assertEqual(self.run_main(), "new_cup")

    def test_midday_slot_reel_still_does_not_block_the_daily_cup(self):
        self.queue("posts", ["cup1"])
        self.queue("merge", ["m1", "m2"])
        self.assertEqual(self.run_main("--midday", "--day", "mon"), "m1")
        self.now += timedelta(hours=7)
        self.assertEqual(self.run_main(), "cup1")


if __name__ == "__main__":
    unittest.main()
