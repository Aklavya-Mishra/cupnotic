"""Lucky-draw safety: the reply bot never says right/wrong on a draw reel, and draw.py reads
comments in the flat-list shape that reply_comments.fetch() returns.

  python -m unittest tests.test_lucky_draw
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import draw  # noqa: E402
import envfile  # noqa: E402
import reply_comments as r  # noqa: E402
from reply_lines import REPLIES  # noqa: E402

ANSWERS = {"draw_reel_1": {"kind": "puzzle", "answer": ["2"]}, "old_reel_1": {"kind": "puzzle", "answer": ["2"]}}


def comment(cid, user, text, ts="2026-12-09T14:00:00+0000"):
    return {"id": cid, "username": user, "text": text, "timestamp": ts}


def media(mid, comments):
    return {"id": mid, "timestamp": "2026-12-09T13:47:00+0000", "comments": comments}


class ReplyBot(unittest.TestCase):
    def run_bot(self, draws):
        posted = []
        ok = SimpleNamespace(ok=True, json=lambda: {})
        fetched = ("cupnotic", [media("m_draw", [comment("c1", "a", "2"), comment("c2", "b", "5"), comment("c3", "c", "wow")]),
                                media("m_old", [comment("c4", "d", "2")])])
        env = {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "t", "REPLY_ANSWERS": json.dumps(ANSWERS)}
        with mock.patch.dict(os.environ, env), mock.patch.object(sys, "argv", ["x"]), \
                mock.patch.object(r, "fetch", return_value=fetched), \
                mock.patch.object(r, "media_index", return_value={"m_draw": "draw_reel_1", "m_old": "old_reel_1"}), \
                mock.patch.object(r, "draw_reels", return_value=draws), \
                mock.patch.object(r, "PAUSE_S", (0, 0)), mock.patch.object(r, "REPLY_DAYS", 10_000), \
                mock.patch.object(r.requests, "post", side_effect=lambda url, data, timeout: posted.append((url, data["message"])) or ok):
            r.main()
        return {url.split("/")[-2]: msg.split(" ", 1)[1] for url, msg in posted}

    def test_draw_reel_replies_are_neutral(self):
        got = self.run_bot({"draw_reel_1"})
        locked = set(REPLIES["puzzle"]["locked"])
        self.assertIn(got["c1"], locked)          # right answer
        self.assertIn(got["c2"], locked)          # wrong answer: same kind of reply
        self.assertIn(got["c3"], REPLIES["puzzle"]["nudge"])  # no guess yet
        self.assertIn(got["c4"], REPLIES["puzzle"]["correct"])  # reel without the draw: unchanged

    def test_locked_lines_never_judge(self):
        for line in REPLIES["puzzle"]["locked"]:
            low = line.lower()
            for word in ("correct", "wrong", "right answer", "nope", "not quite"):
                self.assertNotIn(word, low)

    def test_draw_reels_read_from_captions(self):
        ids = r.draw_reels()
        queue = json.loads((r.ROOT / "posts.json").read_text(encoding="utf-8"))
        self.assertEqual(ids, {p["id"] for p in queue if "LUCKY DRAW" in p["caption"]})


class DrawPick(unittest.TestCase):
    def test_pick_reads_flat_comment_list(self):
        posted = [{"id": "reel_1", "media_id": "m1", "posted_at": "2026-12-09T13:47:00+00:00"}]
        comments = [comment("1", "amy", "2", "2026-12-09T14:00:00+0000"),
                    comment("2", "amy", "5", "2026-12-09T14:01:00+0000"),   # second comment ignored
                    comment("3", "bob", "5", "2026-12-09T14:02:00+0000"),   # wrong
                    comment("4", "cat", "cup 2", "2026-12-09T15:00:00+0000"),
                    comment("5", "dan", "2", "2026-12-10T13:00:00+0000")]   # after the 23 h cutoff
        saved = {}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "posted.json").write_text(json.dumps(posted))
            (root / "reply_answers.json").write_text(json.dumps({"reel_1": {"kind": "puzzle", "answer": ["2"]}}))
            with mock.patch.object(draw, "ROOT", root), mock.patch.dict(os.environ, {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "t"}), \
                    mock.patch.object(draw, "fetch", return_value=("cupnotic", [media("m1", comments)])), \
                    mock.patch.object(draw, "save", side_effect=saved.update):
                draw.pick(SimpleNamespace(reel="reel_1", cutoff_hours=23.0, followers=None, skip=[], prize=20))
        self.assertEqual(saved["entrants"], ["amy", "cat"])
        self.assertIn(saved["winner"], ("amy", "cat"))


    def run_pick(self, root, comments, prev_winner):
        posted = [{"id": "reel_2", "media_id": "m2", "posted_at": "2026-12-10T13:47:00+00:00"}]
        (root / "posted.json").write_text(json.dumps(posted))
        (root / "reply_answers.json").write_text(json.dumps({"reel_2": {"kind": "puzzle", "answer": ["2"]}}))
        (root / "draws").mkdir()
        (root / "draws" / "2026-12-10_reel_1.json").write_text(json.dumps(
            {"date": "2026-12-10", "reel": "reel_1", "winner": prev_winner}))
        saved = {}
        with mock.patch.object(draw, "ROOT", root), mock.patch.object(draw, "DRAWS", root / "draws"),                 mock.patch.dict(os.environ, {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "t"}),                 mock.patch.object(draw, "fetch", return_value=("cupnotic", [media("m2", comments)])),                 mock.patch.object(draw, "save", side_effect=saved.update):
            draw.pick(SimpleNamespace(reel="reel_2", cutoff_hours=23.0, followers=None, skip=[], prize=20))
        return saved

    def test_previous_winner_left_out_when_others_entered(self):
        c = [comment("1", "amy", "2", "2026-12-10T14:00:00+0000"), comment("2", "bob", "2", "2026-12-10T14:01:00+0000")]
        with tempfile.TemporaryDirectory() as d:
            saved = self.run_pick(Path(d), c, "amy")
        self.assertEqual((saved["entrants"], saved["winner"], saved["previous_winner_left_out"]), (["bob"], "bob", "amy"))

    def test_previous_winner_can_win_when_alone(self):
        c = [comment("1", "amy", "2", "2026-12-10T14:00:00+0000")]
        with tempfile.TemporaryDirectory() as d:
            saved = self.run_pick(Path(d), c, "amy")
        self.assertEqual((saved["winner"], saved["previous_winner_left_out"]), ("amy", None))


class EnvFile(unittest.TestCase):
    def test_loads_without_overriding(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"
            p.write_text('# c\nA_X=1\nexport B_X="two"\nC_X=\nD_X=keep\n', encoding="utf-8")
            with mock.patch.dict(os.environ, {"D_X": "env"}, clear=False):
                for k in ("A_X", "B_X", "C_X"):
                    os.environ.pop(k, None)
                envfile.load_env(p)
                self.assertEqual((os.environ["A_X"], os.environ["B_X"], os.environ["D_X"]), ("1", "two", "env"))
                self.assertNotIn("C_X", os.environ)


class FollowerExport(unittest.TestCase):
    def test_zorcha_following_column(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "aud.csv"
            p.write_text("Instagram Username,Following you\n@Amy,Yes\nbob,No\ncat,TRUE\ndan,\n", encoding="utf-8")
            self.assertEqual(draw.read_followers(str(p)), {"amy", "cat"})

    def test_empty_export_means_no_followers(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "empty.csv"
            p.write_text("Instagram Username,Email,Phone,Followers,Following you,Followed by you\n", encoding="utf-8")
            self.assertEqual(draw.read_followers(str(p)), set())

    def test_plain_username_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "list.csv"
            p.write_text("username\namy\nbob\n", encoding="utf-8")
            self.assertEqual(draw.read_followers(str(p)), {"amy", "bob"})



class Masking(unittest.TestCase):
    def test_page_and_clip_hide_names_the_same_way(self):
        import ast
        src = (Path(__file__).resolve().parent.parent / "new_formats" / "fmt_draw.py").read_text(encoding="utf-8")
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "mask")
        ns = {}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "fmt_draw", "exec"), ns)
        import draw_page
        for u in ["___x_straw_berry_x___", "ruzoo87", "lucasrochabertoldo", "meera.k", "dev", "_", "ab"]:
            self.assertEqual(ns["mask"](u), draw_page.mask(u))
        self.assertEqual(draw_page.mask("lucasrochabertoldo"), "luc***ldo")


class PastedFollowers(unittest.TestCase):
    def test_handles_from_a_copied_audience_page(self):
        import run_draw
        page = "Cupnotic\nHome\nAudience\nFollowers (draw)\nExport Audience\nContact\n@\n@Amy.K\n9 Dec\n@\n@__bob__\n9 Dec\n"
        self.assertEqual(run_draw.parse_handles(page), ["__bob__", "amy.k"])

    def test_plain_list_and_own_account_dropped(self):
        import run_draw
        self.assertEqual(run_draw.parse_handles("amy\n\ncupnotic\nbob_1\nnot a name\n"), ["amy", "bob_1"])


if __name__ == "__main__":
    unittest.main()
