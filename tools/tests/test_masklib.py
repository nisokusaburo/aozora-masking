import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from aozora import parse_line  # noqa: E402
from masklib import resolve  # noqa: E402


def doc(*lines):
    return {"paragraphs": [{"id": i + 1, **parse_line(l, [], i + 1)} for i, l in enumerate(lines)]}


D = doc("一人の下人《げにん》が雨やみを待っていた。恐る恐る覗いた。",
        "所々｜丹塗《にぬり》の柱と柱との間")


def run(*cands):
    return resolve(D, list(cands))


def c(p, surface, nth=1, level=1, **kw):
    return {"p": p, "surface": surface, "nth": nth, "level": level, **kw}


class ResolveTest(unittest.TestCase):
    def test_ok_offsets(self):
        r = run(c(1, "待っ", ctx="やみを【待っ】ていた"))
        self.assertEqual(r.errors, [])
        m = r.masks[1][0]
        self.assertEqual((m["s"], m["e"]), (10, 12))  # 一人の下人が雨やみを|待っ

    def test_not_found(self):
        self.assertIn("存在しない", run(c(1, "走っ")).errors[0].msg)

    def test_nth_too_large(self):
        self.assertIn("出現回数", run(c(2, "柱", nth=3)).errors[0].msg)

    def test_overlapping_count(self):
        r = run(c(1, "恐る", nth=2, ctx="恐る【恐る】覗"))
        self.assertEqual(r.errors, [])

    def test_ctx_mismatch_suggests_nth(self):
        e = run(c(2, "柱", nth=1, ctx="柱と【柱】との")).errors
        self.assertEqual(len(e), 1)
        self.assertIn("[2]", e[0].msg)

    def test_ruby_cut(self):
        self.assertIn("ルビ", run(c(2, "丹")).errors[0].msg)
        self.assertIn("ルビ", run(c(1, "人が")).errors[0].msg)

    def test_ruby_whole_ok(self):
        self.assertEqual(run(c(2, "丹塗")).errors, [])
        self.assertEqual(run(c(1, "下人が")).errors, [])

    def test_overlap(self):
        e = run(c(1, "雨やみ"), c(1, "やみを")).errors
        self.assertIn("重なって", e[0].msg)

    def test_bad_level_and_dup(self):
        self.assertIn("レベル", run(c(1, "雨", level=4)).errors[0].msg)
        self.assertIn("重複", run(c(1, "雨"), c(1, "雨")).errors[0].msg)

    def test_missing_paragraph(self):
        self.assertIn("段落", run(c(9, "雨")).errors[0].msg)

    def test_warn_hiragana(self):
        r = run(c(1, "ていた"))
        self.assertEqual(r.errors, [])
        self.assertEqual(r.issues[0].level, "warn")


if __name__ == "__main__":
    unittest.main()
