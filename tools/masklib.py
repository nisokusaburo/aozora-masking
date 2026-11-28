"""マスク候補を文字オフセットに解決し、検証する（生成方法には依存しない）。

候補の形式（生成側が出すもの）:
    {"p": 段落ID, "surface": 表層文字列, "nth": 段落内で何回目の出現か(1始まり),
     "level": 1〜3, "ctx": "前【表層】後"(任意), "reason": 理由}

出現回数は、段落の表層テキスト（ルビの読みを除いた文字列）で、
重なりも含めて 1 文字ずつずらして数える（「恐る恐る」の「恐る」は 2 回）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from aozora import plain_text

CTX_RE = re.compile(r"^(.*)【(.*)】(.*)$", re.S)
KINDS = {"echo": "前後の語の再出", "infer": "描写から推理", "idiom": "慣用句"}
PUNCT = set("、。，．・：；？！「」『』（）〔〕［］｛｝〈〉《》…―─　 \t")


@dataclass
class Issue:
    level: str   # "error" | "warn"
    where: str
    msg: str

    def __str__(self) -> str:
        mark = "エラー" if self.level == "error" else "注意"
        return f"[{mark}] {self.where}: {self.msg}"


@dataclass
class Result:
    masks: dict[int, list[dict]] = field(default_factory=dict)  # 段落ID → マスク
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]


def find_all(text: str, sub: str) -> list[int]:
    out, i = [], text.find(sub)
    while i >= 0:
        out.append(i)
        i = text.find(sub, i + 1)
    return out


def ruby_ranges(segs: list[dict]) -> list[tuple[int, int, str]]:
    out, pos = [], 0
    for s in segs:
        n = len(s.get("t", s.get("rb", "")))
        if "rb" in s:
            out.append((pos, pos + n, s["rb"]))
        pos += n
    return out


def mask_id(c: dict) -> str:
    return f"p{c['p']}-{c['surface']}-{c['nth']}"


def resolve(parsed: dict, candidates: list[dict]) -> Result:
    res = Result()
    paras = {p["id"]: p for p in parsed["paragraphs"]}
    seen_ids: set[str] = set()

    for k, c in enumerate(candidates):
        where = f"#{k + 1} p{c.get('p')}「{c.get('surface')}」"
        err = lambda m: res.issues.append(Issue("error", where, m))  # noqa: E731
        warn = lambda m: res.issues.append(Issue("warn", where, m))  # noqa: E731

        missing = [f for f in ("p", "surface", "nth", "level") if f not in c]
        if missing:
            err(f"項目が足りない: {missing}")
            continue
        para = paras.get(c["p"])
        if para is None:
            err("段落が存在しない")
            continue
        if "heading" in para:
            err("見出しにはマスクを置かない")
            continue
        surface, nth, level = c["surface"], c["nth"], c["level"]
        if not surface:
            err("表層文字列が空")
            continue
        if level not in (1, 2, 3):
            err(f"表示レベルが 1〜3 でない: {level}")
            continue
        kind = c.get("kind")
        if kind is not None and kind not in KINDS:
            err(f"kind が不正: {kind}（{'/'.join(KINDS)} のいずれか）")
            continue
        mid = mask_id(c)
        if mid in seen_ids:
            err("同じマスクが重複している")
            continue
        seen_ids.add(mid)

        text = plain_text(para["segs"])
        hits = find_all(text, surface)
        if not hits:
            err("段落内に存在しない")
            continue
        if not (1 <= nth <= len(hits)):
            err(f"出現回数が合わない（指定 {nth} 回目、実際は {len(hits)} 回）")
            continue
        start = hits[nth - 1]
        end = start + len(surface)

        # 文脈の照合（nth の数え間違いを検出する）
        if c.get("ctx"):
            m = CTX_RE.match(c["ctx"])
            if not m or m.group(2) != surface:
                err(f"ctx の形式が不正: {c['ctx']}")
                continue
            before, after = m.group(1), m.group(3)

            def ctx_ok(s: int) -> bool:
                e = s + len(surface)
                return text[max(0, s - len(before)):s] == before and text[e:e + len(after)] == after

            if not ctx_ok(start):
                good = [n + 1 for n, s in enumerate(hits) if ctx_ok(s)]
                hint = f"（文脈に合うのは {good} 回目）" if good else "（文脈に合う出現がない）"
                err(f"指定の出現位置が ctx と一致しない{hint}: 実際の前後「{text[max(0, start - 6):end + 6]}」")
                continue

        # ルビの途中で切れていないか
        cut = [rb for rs, re_, rb in ruby_ranges(para["segs"])
               if rs < end and start < re_ and not (start <= rs and re_ <= end)]
        if cut:
            err(f"ルビ付きの語の途中で切れている（親文字ごと隠す必要あり）: {cut}")
            continue

        # 注意（エラーではない）
        if any(ch in PUNCT for ch in surface):
            warn("句読点・記号・空白を含む")
        if re.fullmatch(r"[ぁ-ゖー]+", surface):
            warn("ひらがなのみ（助詞・助動詞でないか確認）")
        if len(surface) > 6:
            warn(f"長い（{len(surface)} 文字）")

        res.masks.setdefault(c["p"], []).append(
            {"id": mid, "s": start, "e": end, "lv": level, "ans": surface, "k": kind})

    # 重なりのチェック
    for pid, ms in res.masks.items():
        ms.sort(key=lambda m: m["s"])
        for a, b in zip(ms, ms[1:]):
            if b["s"] < a["e"]:
                res.issues.append(Issue("error", f"p{pid}", f"マスクが重なっている: {a['id']} と {b['id']}"))
    return res


def stats(parsed: dict, res: Result) -> list[str]:
    all_m = [m for ms in res.masks.values() for m in ms]
    n_para = len(parsed["paragraphs"])
    lines = [f"段落数 {n_para}、マスク {len(all_m)} 件"]
    if not all_m:
        return lines
    for lv in (1, 2, 3):
        only = [m for m in all_m if m["lv"] == lv]
        cum = [m for m in all_m if m["lv"] <= lv]
        avg = sum(m["e"] - m["s"] for m in cum) / len(cum) if cum else 0
        lines.append(
            f"  レベル{lv}: このレベル {len(only):3d} 件 / 表示 {len(cum):3d} 件"
            f"（1段落あたり {len(cum) / n_para:.2f}、平均 {avg:.2f} 文字）")
    lengths: dict[int, int] = {}
    for m in all_m:
        lengths[m["e"] - m["s"]] = lengths.get(m["e"] - m["s"], 0) + 1
    lines.append("  文字数の分布: " + "、".join(f"{k}字×{v}" for k, v in sorted(lengths.items())))
    lines.append("  種類別: " + "、".join(
        f"{KINDS.get(k, '未指定')} {sum(1 for m in all_m if m['k'] == k)}"
        for k in [*KINDS, None] if any(m["k"] == k for m in all_m)))
    empty = [p["id"] for p in parsed["paragraphs"] if p["id"] not in res.masks]
    lines.append(f"  マスクのない段落: {empty}")
    return lines
