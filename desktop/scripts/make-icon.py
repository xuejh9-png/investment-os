"""Generate the Investment OS app icon source (1024x1024 PNG).

A placeholder brand mark, deliberately simple and dependency-free: a dark rounded
square with an ascending value series and a baseline. The owner can swap in a real
brand asset later (design-brief-desktop/04 §桌面图标); this exists so the bundle can
ship a real App/Dock icon instead of Tauri's default.

Pure stdlib: PNG is written directly with zlib so no Pillow dependency is required.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIZE = 1024
BG = (16, 20, 30)          # deep navy
PANEL = (23, 29, 43)
BAR = (96, 124, 255)       # accent blue
BAR_TOP = (140, 165, 255)
BASELINE = (70, 80, 104)
INK = (232, 236, 245)


def rounded_square_alpha(x: int, y: int, radius: int, size: int) -> bool:
    """True when (x, y) is inside a rounded square of the given size."""
    if x < 0 or y < 0 or x >= size or y >= size:
        return False
    cx = min(max(x, radius), size - radius)
    cy = min(max(y, radius), size - radius)
    dx, dy = x - cx, y - cy
    return dx * dx + dy * dy <= radius * radius


def blend(base: tuple[int, int, int], over: tuple[int, int, int], alpha: float) -> tuple[int, int, int]:
    return tuple(int(round(b + (o - b) * alpha)) for b, o in zip(base, over))


def build_pixels() -> bytearray:
    rows = bytearray()
    radius = int(SIZE * 0.22)
    margin = int(SIZE * 0.06)
    inner = SIZE - 2 * margin

    # Bars: ascending series, in the style of a value chart.
    bar_count = 5
    gap = int(inner * 0.045)
    bar_w = (inner - gap * (bar_count - 1)) // bar_count
    heights = [0.34, 0.46, 0.41, 0.62, 0.80]
    base_y = margin + int(inner * 0.86)

    for y in range(SIZE):
        rows.append(0)  # PNG filter byte
        for x in range(SIZE):
            if not rounded_square_alpha(x, y, radius, SIZE):
                rows.extend((0, 0, 0, 0))
                continue
            colour = BG if y < SIZE * 0.5 else PANEL
            # soft vertical gradient
            t = y / SIZE
            colour = blend(BG, PANEL, min(1.0, t * 1.2))

            # baseline rule
            if base_y - 6 <= y <= base_y:
                colour = blend(colour, BASELINE, 0.85)

            # bars
            for index, height in enumerate(heights):
                bx = margin + index * (bar_w + gap)
                top = base_y - int(inner * height)
                if bx <= x < bx + bar_w and top <= y <= base_y - 6:
                    shade = (y - top) / max(1, (base_y - 6 - top))
                    colour = blend(colour, BAR_TOP if shade < 0.28 else BAR, 1.0)
                    break
            rows.extend((*colour, 255))
    return rows


def write_png(path: Path, raw: bytearray) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)  # 8-bit RGBA
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "src-tauri" / "app-icon.png"
    write_png(target, build_pixels())
    print(f"wrote {target} ({target.stat().st_size / 1024:.1f} kB)")
