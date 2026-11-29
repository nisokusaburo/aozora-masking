"""青空文庫から作品を取得する。

1. 公式の作品リスト（list_person_all_extended_utf8.zip）を取得する
2. 対象作品の行を探し、作品著作権フラグが「なし」であることを確認する
   （「あり」なら中止する）
3. テキストファイルの zip を取得して data/raw/<slug>/ に保存し、
   中の .txt を取り出す。確認した作品リストの行は check.json に残す

使い方: python tools/fetch.py rashomon
"""
from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_URL = "https://www.aozora.gr.jp/index_pages/list_person_all_extended_utf8.zip"
CATALOG_DIR = ROOT / "data" / "catalog"  # .gitignore 対象（数 MB あるため）

# 対象作品。作品名と著者で作品リストを引き、文字遣いの優先順に版を選ぶ
WORKS = {
    "rashomon": {"title": "羅生門", "author": ("芥川", "竜之介")},
    "yumejuya": {"title": "夢十夜", "author": ("夏目", "漱石")},
    "sangetsuki": {"title": "山月記", "author": ("中島", "敦")},
    "hashiremerosu": {"title": "走れメロス", "author": ("太宰", "治")},
    "chumon": {"title": "注文の多い料理店", "author": ("宮沢", "賢治")},
    "remon": {"title": "檸檬", "author": ("梶井", "基次郎")},
}
KANA_PREFERENCE = ["新字新仮名", "新字旧仮名", "旧字新仮名", "旧字旧仮名"]

UA = "aozora-masking-personal/0.1"


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def load_catalog() -> list[dict]:
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    zpath = CATALOG_DIR / "list_person_all_extended_utf8.zip"
    if not zpath.exists():
        print(f"作品リストを取得: {CATALOG_URL}")
        zpath.write_bytes(download(CATALOG_URL))
    with zipfile.ZipFile(zpath) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        text = z.read(name).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def pick_row(rows: list[dict], spec: dict) -> dict:
    last, first = spec["author"]
    cands = [
        r for r in rows
        if r["作品名"] == spec["title"] and r["姓"] == last and r["名"] == first
        and r["役割フラグ"] == "著者"
    ]
    if not cands:
        sys.exit(f"作品リストに見つからない: {spec}")
    # 著作権フラグ「なし」以外は候補から外す
    for r in cands:
        print(f"  候補: 作品ID={r['作品ID']} 文字遣い={r['文字遣い種別']} "
              f"作品著作権={r['作品著作権フラグ']} 人物著作権={r['人物著作権フラグ']}")
    ok = [r for r in cands if r["作品著作権フラグ"] == "なし" and r["人物著作権フラグ"] == "なし"]
    if not ok:
        sys.exit("著作権フラグが「なし」の版がないため中止")
    ok.sort(key=lambda r: KANA_PREFERENCE.index(r["文字遣い種別"])
            if r["文字遣い種別"] in KANA_PREFERENCE else 99)
    return ok[0]


def main(slug: str) -> None:
    spec = WORKS[slug]
    row = pick_row(load_catalog(), spec)
    print(f"選択: 作品ID={row['作品ID']} {row['作品名']} ({row['文字遣い種別']})")
    url = row["テキストファイルURL"]
    if not url:
        sys.exit("テキストファイルURLが空")
    out = ROOT / "data" / "raw" / slug
    out.mkdir(parents=True, exist_ok=True)
    data = download(url)
    zname = url.rsplit("/", 1)[-1]
    (out / zname).write_bytes(data)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        txts = [n for n in z.namelist() if n.lower().endswith(".txt")]
        if len(txts) != 1:
            sys.exit(f"zip 内の .txt が 1 つではない: {z.namelist()}")
        (out / "source.sjis.txt").write_bytes(z.read(txts[0]))
    keep = ["作品ID", "作品名", "作品名読み", "副題", "文字遣い種別", "作品著作権フラグ",
            "人物ID", "姓", "名", "人物著作権フラグ", "図書カードURL", "テキストファイルURL",
            "テキストファイル最終更新日", "底本名1", "底本出版社名1", "入力者", "校正者"]
    check = {k: row.get(k, "") for k in keep}
    (out / "check.json").write_text(json.dumps(check, ensure_ascii=False, indent=2) + "\n",
                                    encoding="utf-8")
    print(f"保存: {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in WORKS:
        sys.exit(f"使い方: python tools/fetch.py {{{'|'.join(WORKS)}}}")
    main(sys.argv[1])
