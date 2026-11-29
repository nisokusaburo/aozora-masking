"""検証してから、アプリ用データ docs/works/<slug>.json と docs/works/index.json を書き出す。
エラーが 1 件でもあれば書き出さない。

使い方: python tools/resolve_masks.py rashomon
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate import run  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WORKS = ROOT / "docs" / "works"


def dump(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8", newline="\n")


def main(slug: str) -> None:
    parsed, cand, res = run(slug)
    if res.errors:
        sys.exit(f"\nエラー {len(res.errors)} 件のため書き出しを中止")

    paragraphs = []
    for p in parsed["paragraphs"]:
        q = {k: p[k] for k in ("id", "indent", "blockIndent", "box", "align", "heading", "segs") if k in p}
        if p["id"] in res.masks:
            q["masks"] = [{k: m[k] for k in ("id", "s", "e", "lv", "k") if m.get(k) is not None}
                          for m in res.masks[p["id"]]]
        paragraphs.append(q)
    work = {
        "slug": slug,
        "title": parsed["title"],
        "author": parsed["author"],
        "aozora": parsed["aozora"],
        "colophon": parsed["colophon"],
        "criteriaVersion": cand.get("criteriaVersion", 1),
        "paragraphs": paragraphs,
    }
    WORKS.mkdir(parents=True, exist_ok=True)
    dump(WORKS / f"{slug}.json", work)

    # 作品一覧を作り直す
    index = []
    for f in sorted(WORKS.glob("*.json")):
        if f.name == "index.json":
            continue
        w = json.loads(f.read_text(encoding="utf-8"))
        ms = [m for p in w["paragraphs"] for m in p.get("masks", [])]
        chars = sum(len(s.get("t", s.get("rb", ""))) for p in w["paragraphs"] for s in p["segs"])
        index.append({
            "slug": w["slug"], "title": w["title"], "author": w["author"],
            "chars": chars,
            "masks": [sum(1 for m in ms if m["lv"] <= lv) for lv in (1, 2, 3)],
            # 種類別の件数（レベルごとの累計）。一覧の説明文の割合に使う
            "kinds": {k: [sum(1 for m in ms if m["k"] == k and m["lv"] <= lv) for lv in (1, 2, 3)]
                      for k in ("echo", "infer", "idiom")},
        })
    dump(WORKS / "index.json", {"works": index})
    print(f"\n書き出し: docs/works/{slug}.json、docs/works/index.json")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("使い方: python tools/resolve_masks.py <slug>")
    main(sys.argv[1])
