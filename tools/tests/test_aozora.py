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
        p, w = segs("あいう［＃「あいう」に傍線］")
        self.assertEqual(plain_text(p["segs"]), "あいう")
        self.assertEqual(len(w), 1)


class HeadingEmphasisTest(unittest.TestCase):
    def test_heading(self):
        p, w = segs("［＃５字下げ］第一夜［＃「第一夜」は中見出し］")
        self.assertEqual(p["heading"], 2)
        self.assertNotIn("blockIndent", p)
        self.assertEqual(plain_text(p["segs"]), "第一夜")
        self.assertEqual(w, [])

    def test_block_indent(self):
        p, _ = segs("［＃２字下げ］あいう")
        self.assertEqual(p["blockIndent"], 2)

    def test_range_indent(self):
        doc = parse_document("\n".join([
            "題", "著者", "", "まえ", "［＃ここから３字下げ、罫囲み、横書き］",
            "いち", "に", "［＃ここで字下げ終わり］", "あと", "", "底本：x"]))
        ps = doc["paragraphs"]
        self.assertEqual([p.get("blockIndent") for p in ps], [None, 3, 3, None])
        self.assertTrue(ps[1].get("box"))
        self.assertEqual(len(doc["warnings"]), 1)  # 横書きは無視して警告

    def test_emphasis(self):
        p, w = segs("生きもののさだめ［＃「さだめ」に傍点］だ")
        self.assertEqual(p["segs"], [{"t": "生きものの"}, {"t": "さだめ", "em": True}, {"t": "だ"}])
        self.assertEqual(w, [])

    def test_emphasis_on_ruby(self):
        p, w = segs("自分の人間《にんげん》［＃「人間」に傍点］が")
        self.assertEqual(p["segs"], [{"t": "自分の"}, {"rb": "人間", "rt": "にんげん", "em": True}, {"t": "が"}])
        self.assertEqual(w, [])

    def test_emphasis_two_same(self):
        p, _ = segs("人間［＃「人間」に傍点］と人間［＃「人間」に傍点］")
        self.assertEqual([s.get("em", False) for s in p["segs"]], [True, False, True])

    def test_emphasis_not_found_warns(self):
        _, w = segs("あいう［＃「えお」に傍点］")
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
