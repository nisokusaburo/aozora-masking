import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from aozora import menkuten_to_char, parse_document, parse_line, plain_text  # noqa: E402


def segs(line):
    w = []
    p = parse_line(line, w, 1)
    return p, w


class RubyTest(unittest.TestCase):
    def test_implicit_kanji_run(self):
        p, w = segs("一人の下人《げにん》が")
        self.assertEqual(p["segs"], [{"t": "一人の"}, {"rb": "下人", "rt": "げにん"}, {"t": "が"}])
        self.assertEqual(w, [])

    def test_explicit_pipe(self):
        p, _ = segs("所々｜丹塗《にぬり》の")
        self.assertEqual(p["segs"], [{"t": "所々"}, {"rb": "丹塗", "rt": "にぬり"}, {"t": "の"}])

    def test_kanji_run_stops_at_kana(self):
        p, _ = segs("剥《は》げた")
        self.assertEqual(p["segs"], [{"rb": "剥", "rt": "は"}, {"t": "げた"}])

    def test_odoriji_in_base(self):
        p, _ = segs("黒洞々《こくとうとう》たる")
        self.assertEqual(p["segs"][0], {"rb": "黒洞々", "rt": "こくとうとう"})

    def test_plain_text(self):
        p, _ = segs("　ある日の下人《げにん》が")
        self.assertEqual(plain_text(p["segs"]), "ある日の下人が")
        self.assertEqual(p["indent"], 1)


class GaijiTest(unittest.TestCase):
    def test_menkuten_plane1(self):
        self.assertEqual(menkuten_to_char(1, 88, 81), "眶")  # 目＋匡

    def test_menkuten_plane2(self):
        self.assertEqual(menkuten_to_char(2, 12, 93), "扭")  # てへん＋丑

    def test_gaiji_with_ruby(self):
        p, w = segs("※［＃「てへん＋丑」、第4水準2-12-93］《ね》じ倒した")
        self.assertEqual(p["segs"][0], {"rb": "扭", "rt": "ね"})
        self.assertEqual(w, [])

    def test_unicode_form(self):
        p, _ = segs("※［＃「弓＋彦」、U+5F65、10-1］")
        self.assertEqual(plain_text(p["segs"]), "彥")


class AnnotationTest(unittest.TestCase):
    def test_align(self):
        p, w = segs("［＃地から１字上げ］（大正四年九月）")
        self.assertEqual(p["align"], "end")
        self.assertEqual(plain_text(p["segs"]), "（大正四年九月）")
        self.assertEqual(w, [])

    def test_unknown_annotation_warns(self):
        p, w = segs("あいう［＃「あいう」に傍点］")
        self.assertEqual(plain_text(p["segs"]), "あいう")
        self.assertEqual(len(w), 1)


class DocumentTest(unittest.TestCase):
    def test_split(self):
        text = "題\n著者\n\n-----\n記号\n-----\n\n　本文一。\n「会話」\n\n\n底本：「本」\n入力：誰\n"
        d = parse_document(text)
        self.assertEqual(d["title"], "題")
        self.assertEqual([plain_text(p["segs"]) for p in d["paragraphs"]], ["本文一。", "「会話」"])
        self.assertEqual(d["colophon"], ["底本：「本」", "入力：誰"])


if __name__ == "__main__":
    unittest.main()
