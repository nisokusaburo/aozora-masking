"""アプリのアイコン（SVG と PNG 192/512）を作る。標準ライブラリだけで PNG を書く。

図柄: 茶色の地に縦一列の 3 マス。真ん中のマスだけ「隠れた語」の色。
使い方: python tools/make_icons.py
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "icons"
BG = (0x8A, 0x5A, 0x2B)
PAPER = (0xF6, 0xF1, 0xE7)
MASK = (0xCF, 0xC3, 0xAE)
# 512 基準の矩形 (x, y, w, h, 色)
RECTS = [(196, 76, 120, 104, PAPER), (196, 204, 120, 104, MASK), (196, 332, 120, 104, PAPER)]


def svg() -> str:
    body = "".join(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#{c[0]:02x}{c[1]:02x}{c[2]:02x}"/>'
        for x, y, w, h, c in RECTS)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
            f'<rect width="512" height="512" rx="96" fill="#{BG[0]:02x}{BG[1]:02x}{BG[2]:02x}"/>{body}</svg>\n')


def png(size: int) -> bytes:
    k = size / 512
    rows = []
    for py in range(size):
        row = bytearray([0])
        for px in range(size):
            col = BG
            for x, y, w, h, c in RECTS:
                if x * k <= px < (x + w) * k and y * k <= py < (y + h) * k:
                    col = c
            row += bytes(col)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icon.svg").write_text(svg(), encoding="utf-8", newline="\n")
    for s in (192, 512):
        (OUT / f"icon-{s}.png").write_bytes(png(s))
    print("保存:", OUT)
