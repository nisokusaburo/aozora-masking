"""マスク候補を検証し、問題の一覧と統計を出す（data/reports/<slug>.txt にも保存）。

使い方: python tools/validate.py rashomon
終了コード: エラーがあれば 1
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from masklib import resolve, stats  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def load(slug: str):
    parsed = json.loads((ROOT / "data" / "parsed" / f"{slug}.json").read_text(encoding="utf-8"))
    cand = json.loads((ROOT / "data" / "candidates" / f"{slug}.json").read_text(encoding="utf-8"))
    return parsed, cand


def run(slug: str):
    parsed, cand = load(slug)
    res = resolve(parsed, cand["masks"])
    lines = [f"■ {parsed['title']}（{slug}）", f"候補 {len(cand['masks'])} 件"]
    lines += [str(i) for i in res.issues] or ["問題なし"]
    lines += [""] + stats(parsed, res)
    report = "\n".join(lines) + "\n"
    out = ROOT / "data" / "reports" / f"{slug}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8", newline="\n")
    print(report, end="")
    return parsed, cand, res


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("使い方: python tools/validate.py <slug>")
    _, _, r = run(sys.argv[1])
    sys.exit(1 if r.errors else 0)
