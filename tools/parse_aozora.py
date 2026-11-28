"""data/raw/<slug>/source.sjis.txt → data/parsed/<slug>.json

使い方: python tools/parse_aozora.py rashomon
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aozora import parse_document  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main(slug: str) -> None:
    raw = ROOT / "data" / "raw" / slug
    text = (raw / "source.sjis.txt").read_bytes().decode("cp932")
    doc = parse_document(text)
    check = json.loads((raw / "check.json").read_text(encoding="utf-8"))
    doc = {
        "slug": slug,
        "aozora": {
            "workId": check["作品ID"],
            "kana": check["文字遣い種別"],
            "card": check["図書カードURL"],
            "copyright": check["作品著作権フラグ"],
        },
        **doc,
    }
    out = ROOT / "data" / "parsed" / f"{slug}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8", newline="\n")
    n_ruby = sum(1 for p in doc["paragraphs"] for s in p["segs"] if "rb" in s)
    print(f"{doc['title']} / {doc['author']}: 段落 {len(doc['paragraphs'])}、ルビ {n_ruby}")
    for w in doc["warnings"]:
        print("  警告:", w)
    print(f"保存: {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("使い方: python tools/parse_aozora.py <slug>")
    main(sys.argv[1])
