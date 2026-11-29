"""青空文庫の記法を解析する（parse_aozora.py と tests が使う）。

段落 = 本文の 1 行。段落の中身は「セグメント」の配列で表す:
    {"t": "普通の文字列"}
    {"rb": "親文字", "rt": "ルビ"}
マスクの文字オフセットは、全セグメントの表層（t / rb）を連結した文字列で数える。
"""
from __future__ import annotations

import re
import unicodedata

GAIJI_RE = re.compile(r"※［＃([^］]*)］")
ANNOT_RE = re.compile(r"［＃([^］]*)］")
MENKUTEN_RE = re.compile(r"(?<!\d)([12])-(\d{1,2})-(\d{1,2})(?!\d)")
UCS_RE = re.compile(r"U\+([0-9A-Fa-f]{4,6})")
GETA = "〓"  # 変換できない外字の代わりに表示する文字

KANJI_EXTRA = set("々〆〇ヶヵ") | {GETA}


def is_kanji(ch: str) -> bool:
    if ch in KANJI_EXTRA:
        return True
    name = unicodedata.name(ch, "")
    return name.startswith(("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH"))


def menkuten_to_char(men: int, ku: int, ten: int) -> str | None:
    """JIS X 0213 の面区点番号を Unicode 文字列にする（Python 標準の codec を使用）。"""
    if not (1 <= ku <= 94 and 1 <= ten <= 94):
        return None
    b = bytes([0xA0 + ku, 0xA0 + ten])
    if men == 2:
        b = b"\x8f" + b
    try:
        s = b.decode("euc_jisx0213")
    except UnicodeDecodeError:
        return None
    return s or None


def resolve_gaiji(desc: str) -> str | None:
    m = UCS_RE.search(desc)
    if m:
        return chr(int(m.group(1), 16))
    m = MENKUTEN_RE.search(desc)
    if m:
        return menkuten_to_char(*(int(x) for x in m.groups()))
    return None


# 行頭にあれば段落の書式として扱う注記
ALIGN_ANNOTS = {
    re.compile(r"^地から[０-９\d]+字上げ$"): "end",
    re.compile(r"^地付き$"): "end",
}
INDENT_RE = re.compile(r"^([０-９\d]+)字下げ$")
RANGE_START_RE = re.compile(r"^［＃ここから([０-９\d]+)字下げ(?:、(.+))?］$")
RANGE_END_RE = re.compile(r"^［＃ここで字下げ終わり］$")
RANGE_OPTS = {"罫囲み": "box"}  # 範囲字下げに付く書式で対応するもの
HEADING_RE = re.compile(r"^「(.+)」は(大|中|小)見出し$")
EMPH_RE = re.compile(r"^「(.+)」に傍点$")
EM_OPEN, EM_CLOSE = "", ""  # 傍点範囲の一時的な目印（解析後に取り除く）


def _zen2int(s: str) -> int:
    return int(s.translate(str.maketrans("０１２３４５６７８９", "0123456789")))


def _mark_emphasis(line: str, warnings: list[str], lineno: int) -> str:
    """［＃「X」に傍点］ を、直前の X を目印で囲む形に置き換える。
    直前が X《ルビ》 の場合はルビ記法ごと囲む。"""
    out = ""
    pos = 0
    for m in ANNOT_RE.finditer(line):
        out += line[pos:m.start()]
        pos = m.end()
        em = EMPH_RE.match(m.group(1))
        if not em:
            out += m.group(0)
            continue
        target = em.group(1)
        rm = re.search(r"《[^》]*》$", out)
        body = out[:rm.start()] if rm else out
        if body.endswith(target):
            start = len(body) - len(target)
            out = out[:start] + EM_OPEN + out[start:] + EM_CLOSE
        else:
            warnings.append(f"{lineno}行目: 傍点の対象が直前に見つからない: {target}")
    return out + line[pos:]


def _apply_emphasis(segs: list[dict], warnings: list[str], lineno: int) -> list[dict]:
    out: list[dict] = []
    em = False
    for s in segs:
        if "rb" in s:
            if EM_OPEN in s["rb"] or EM_CLOSE in s["rb"]:
                warnings.append(f"{lineno}行目: 傍点がルビの途中にかかっている（傍点を無視）")
                s = {**s, "rb": s["rb"].replace(EM_OPEN, "").replace(EM_CLOSE, "")}
            out.append({**s, "em": True} if em else s)
            continue
        for part in re.split(f"([{EM_OPEN}{EM_CLOSE}])", s["t"]):
            if part == EM_OPEN:
                em = True
            elif part == EM_CLOSE:
                em = False
            elif part:
                out.append({"t": part, "em": True} if em else {"t": part})
    # 隣り合う同じ種類のテキストをまとめる
    merged: list[dict] = []
    for s in out:
        if merged and "t" in s and "t" in merged[-1] and s.get("em") == merged[-1].get("em"):
            merged[-1] = {**merged[-1], "t": merged[-1]["t"] + s["t"]}
        else:
            merged.append(s)
    return merged


def parse_line(line: str, warnings: list[str], lineno: int) -> dict:
    """本文 1 行を段落 dict にする。"""
    para: dict = {}

    # 外字（※［＃…］）を先に文字へ置き換える
    gaiji_notes = []

    def _gaiji(m: re.Match) -> str:
        desc = m.group(1)
        ch = resolve_gaiji(desc)
        if ch is None:
            warnings.append(f"{lineno}行目: 外字を変換できない: {desc}")
            gaiji_notes.append({"desc": desc, "char": None})
            return GETA
        gaiji_notes.append({"desc": desc, "char": ch})
        return ch

    line = GAIJI_RE.sub(_gaiji, line)
    line = _mark_emphasis(line, warnings, lineno)

    # 残りの注記（［＃…］）。書式として分かるものは段落属性に、それ以外は警告して除く
    def _annot(m: re.Match) -> str:
        body = m.group(1)
        for pat, align in ALIGN_ANNOTS.items():
            if pat.match(body):
                para["align"] = align
                return ""
        hm = HEADING_RE.match(body)
        if hm:
            para["heading"] = {"大": 1, "中": 2, "小": 3}[hm.group(2)]
            return ""
        im = INDENT_RE.match(body)
        if im and m.start() == 0:
            para["blockIndent"] = _zen2int(im.group(1))
            return ""
        warnings.append(f"{lineno}行目: 未対応の注記を除去: ［＃{body}］")
        return ""

    line = ANNOT_RE.sub(_annot, line)

    # 行頭の全角スペースは字下げとして扱う
    stripped = line.lstrip("　")
    if len(stripped) != len(line):
        para["indent"] = len(line) - len(stripped)
    line = stripped

    para["segs"] = _apply_emphasis(parse_ruby(line, warnings, lineno), warnings, lineno)
    if "heading" in para:
        para.pop("blockIndent", None)  # 見出しの字下げは表示側で扱う
    if gaiji_notes:
        para["gaiji"] = gaiji_notes
    return para


def parse_ruby(line: str, warnings: list[str], lineno: int) -> list[dict]:
    segs: list[dict] = []
    buf = ""          # まだ確定していない文字列
    pipe_at = None    # ｜ の位置（buf 内のインデックス）
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "｜":
            pipe_at = len(buf)
            i += 1
            continue
        if ch == "《":
            j = line.find("》", i)
            if j < 0:
                warnings.append(f"{lineno}行目: 》が閉じていない")
                buf += line[i:]
                break
            rt = line[i + 1:j]
            if pipe_at is not None:
                start = pipe_at
            else:
                start = len(buf)
                while start > 0 and is_kanji(buf[start - 1]):
                    start -= 1
            base = buf[start:]
            if not base:
                warnings.append(f"{lineno}行目: ルビの親文字が見つからない: 《{rt}》")
                buf += line[i:j + 1]
            else:
                if start > 0:
                    segs.append({"t": buf[:start]})
                segs.append({"rb": base, "rt": rt})
                buf = ""
            pipe_at = None
            i = j + 1
            continue
        buf += ch
        i += 1
    if pipe_at is not None:
        warnings.append(f"{lineno}行目: ｜の後にルビがない")
    if buf:
        segs.append({"t": buf})
    return segs


def plain_text(segs: list[dict]) -> str:
    return "".join(s.get("t", s.get("rb", "")) for s in segs)


def split_document(text: str) -> tuple[str, str, list[str], list[str]]:
    """原文を (題名, 著者, 本文行, 底本以降の行) に分ける。"""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    title, author = lines[0].strip(), lines[1].strip()
    i = 2
    # 冒頭の「テキスト中に現れる記号について」ブロックを飛ばす
    rule = [k for k, l in enumerate(lines[:60]) if l.startswith("-----")]
    if len(rule) >= 2:
        i = rule[1] + 1
    end = next((k for k in range(i, len(lines)) if lines[k].startswith("底本：")), len(lines))
    body = lines[i:end]
    footer = lines[end:]
    # 前後の空行を除く
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    while footer and not footer[-1].strip():
        footer.pop()
    return title, author, body, footer


def parse_document(text: str) -> dict:
    title, author, body, footer = split_document(text)
    warnings: list[str] = []
    paragraphs = []
    block: dict = {}  # 「ここから N字下げ」〜「ここで字下げ終わり」の範囲内で各段落に付ける属性
    for n, line in enumerate(body):
        if not line.strip():
            continue  # 空行は段落にしない
        rs = RANGE_START_RE.match(line.strip())
        if rs:
            block = {"blockIndent": _zen2int(rs.group(1))}
            for opt in (rs.group(2) or "").split("、"):
                if opt in RANGE_OPTS:
                    block[RANGE_OPTS[opt]] = True
                elif opt:
                    warnings.append(f"{n + 1}行目: 未対応の範囲書式を無視: {opt}")
            continue
        if RANGE_END_RE.match(line.strip()):
            block = {}
            continue
        para = parse_line(line, warnings, n + 1)
        if block and not para.get("heading"):
            para = {**block, **para}
        para = {"id": len(paragraphs) + 1, **para}
        paragraphs.append(para)
    return {
        "title": title,
        "author": author,
        "paragraphs": paragraphs,
        "colophon": footer,
        "warnings": warnings,
    }
