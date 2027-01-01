"""Generate the WorldCams PWA icons as plain PNG files (no external libraries)."""
import math
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "site", "icons")
BG = (13, 17, 23)
LINE = (150, 168, 190)
ACCENT = (255, 180, 84)
RED = (255, 90, 79)
WHITE = (255, 255, 255)


def png(size, pixel_fn):
    """pixel_fn(x, y) -> (r, g, b, a)"""
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            r, g, b, a = pixel_fn(x, y)
            raw += bytes((r, g, b, a))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def blend(dst, src, a):
    return tuple(int(dst[i] * (1 - a) + src[i] * a) for i in range(3))


def draw_icon(size, pad_frac=0.0):
    """Globe with meridians and a red live dot, drawn with signed distance tests."""
    scale = size / 512.0
    cx = cy = size / 2.0
    R = (512 * (1 - pad_frac * 2)) / 2.0 * scale
    stroke = max(1.5, 20 * scale)
    dotx = cx + R * 0.52
    doty = cy - R * 0.52
    dotr = R * 0.27

    def px(x, y):
        # rounded-square background
        x0, y0 = x + 0.5, y + 0.5
        col = BG
        r = R * 0.19  # corner radius for the plate
        half = size / 2.0
        dx = max(abs(x0 - half) - (half - r), 0)
        dy = max(abs(y0 - half) - (half - r), 0)
        if pad_frac == 0 and math.hypot(dx, dy) > r:
            return (0, 0, 0, 0)

        # outer circle
        d = math.hypot(x0 - cx, y0 - cy)
        if abs(d - R) <= stroke * 0.55:
            col = blend(col, LINE, 0.95)
        # meridians: ellipses
        for k in (0.42, 0.78):
            if abs(x0 - cx) <= R * k and d <= R:
                # ellipse x = cx + (R*k) * sin(t); approximate with distance field
                ex = (x0 - cx) / (R * k)
                ey = (y0 - cy) / R
                if abs(ex * ex + ey * ey - 1) * min(R * k, R) <= stroke * 0.5:
                    col = blend(col, LINE, 0.8)
        # equator
        if abs(y0 - cy) <= stroke * 0.55 and abs(x0 - cx) <= R:
            col = blend(col, LINE, 0.85)
        # live dot with dark ring
        dd = math.hypot(x0 - dotx, y0 - doty)
        if dd <= dotr + stroke * 0.9:
            col = BG
        if dd <= dotr:
            col = blend(col, RED, 1.0)
            # small white highlight
            if math.hypot(x0 - (dotx - dotr * 0.3), y0 - (doty - dotr * 0.3)) <= dotr * 0.22:
                col = blend(col, WHITE, 0.9)
        return (int(col[0]), int(col[1]), int(col[2]), 255)

    return png(size, px)


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, size, pad in (
        ("icon-192.png", 192, 0.0),
        ("icon-512.png", 512, 0.0),
        ("icon-maskable-512.png", 512, 0.12),
        ("apple-touch-icon.png", 180, 0.0),
        ("favicon-32.png", 32, 0.0),
    ):
        data = draw_icon(size, pad)
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(data)
        print("wrote", name, len(data))

    svg = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
<rect width="32" height="32" rx="7" fill="#0d1117"/>
<circle cx="16" cy="16" r="11" fill="none" stroke="#96a8be" stroke-width="1.8"/>
<path d="M5 16h22M16 5c3.4 3.4 3.4 18.6 0 22M16 5c-3.4 3.4-3.4 18.6 0 22" fill="none" stroke="#96a8be" stroke-width="1.4"/>
<circle cx="22.4" cy="9.6" r="4.4" fill="#ff5a4f" stroke="#0d1117" stroke-width="1.8"/>
</svg>
'''
    with open(os.path.join(OUT, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    print("wrote favicon.svg")


if __name__ == "__main__":
    sys.exit(main())
