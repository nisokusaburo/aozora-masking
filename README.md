# マスキング読書（個人用試作）

青空文庫の作品を、ところどころの単語を隠した状態で読むスマホ向け Web アプリ。
隠れた語を頭で推測し、タップで答えを見て、任意で ✓／✗ の自己採点をする。

## 構成

| パス | 役割 |
|---|---|
| `tools/fetch.py` | 作品リスト CSV で著作権フラグ「なし」を確認し、作品 zip を取得 |
| `tools/parse_aozora.py` | 青空文庫記法 → 段落ごとの構造化 JSON（`data/parsed/`） |
| `data/candidates/` | マスク候補（生成部分。現在は Claude Code が手作業で作成） |
| `tools/resolve_masks.py` | 候補（表層文字列＋出現回数）→ 文字オフセットに解決し、アプリ用 JSON を出力 |
| `tools/validate.py` | 検証と統計（`data/reports/`） |
| `docs/` | アプリ本体（ビルド不要。GitHub Pages の公開元） |

## マスクの基準

- 前後の文脈から推測できる自立語（名詞・動詞・形容詞など）のみ
- 固有名詞・造語・現代人に意味の分からない古語・文脈で決まらない語は隠さない
- 活用語は「漢字＋その語の送り仮名」まで隠し、助詞・助動詞は含めない（例：「□□ていた」→ 待っ）
- 1 文字 = 1 マス（表記の文字数）。ルビ付きの語は親文字ごと隠し、ルビも隠す
- 表示レベル 1（少なめ）⊂ 2（普通）⊂ 3（多め）

## 使い方

```
python tools/fetch.py rashomon
python tools/parse_aozora.py rashomon
python tools/resolve_masks.py rashomon   # 検証も実行
python -m http.server -d docs 8000       # http://localhost:8000/
```

## テキストについて

本文は青空文庫（https://www.aozora.gr.jp/）のファイルを使用しています。
底本・入力者・校正者の情報は各作品のデータとアプリ内に表示しています。
