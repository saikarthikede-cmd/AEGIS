"""Generate the AEGIS application icon (1024x1024 RGBA PNG).

Pure standard library so it works before any imaging dependency is installed.
Draws a teal gradient shield with a dark inner shield and a keyhole, with
2x supersampling for smooth edges.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIZE = 1024
SS = 2  # supersampling factor


def _shield_points(cx: float, cy: float, w: float, h: float) -> list[tuple[float, float]]:
    """Return a shield outline polygon centred at (cx, cy)."""
    return [
        (cx, cy - h * 0.5),
        (cx + w * 0.5, cy - h * 0.34),
        (cx + w * 0.5, cy + h * 0.02),
        (cx + w * 0.42, cy + h * 0.28),
        (cx, cy + h * 0.5),
        (cx - w * 0.42, cy + h * 0.28),
        (cx - w * 0.5, cy + h * 0.02),
        (cx - w * 0.5, cy - h * 0.34),
    ]


def _inside(poly: list[tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def build_pixels() -> bytearray:
    width = SIZE * SS
    pixels = bytearray(width * width)  # alpha accumulation mask for shield

    outer = _shield_points(width / 2, width / 2, width * 0.74, width * 0.86)
    inner = _shield_points(width / 2, width / 2, width * 0.56, width * 0.66)

    keyhole_circle = (width / 2, width * 0.46, width * 0.085)
    keyhole_stem = (width / 2, width * 0.56, width * 0.05, width * 0.14)

    for yy in range(width):
        base = yy * width
        for xx in range(width):
            if not _inside(outer, xx + 0.5, yy + 0.5):
                continue
            alpha = 0
            if not _inside(inner, xx + 0.5, yy + 0.5):
                alpha = 255
            else:
                dx = xx + 0.5 - keyhole_circle[0]
                dy = yy + 0.5 - keyhole_circle[1]
                if dx * dx + dy * dy <= keyhole_circle[2] ** 2:
                    alpha = 255
                elif (
                    abs(xx + 0.5 - keyhole_stem[0]) <= keyhole_stem[2]
                    and keyhole_stem[1] - keyhole_stem[3] / 2
                    <= yy + 0.5
                    <= keyhole_stem[1] + keyhole_stem[3] / 2
                ):
                    alpha = 255
            pixels[base + xx] = alpha

    # Downsample alpha mask.
    out = bytearray(SIZE * SIZE)
    step = SS * SS
    for y in range(SIZE):
        for x in range(SIZE):
            total = 0
            for sy in range(SS):
                row = (y * SS + sy) * width + x * SS
                for sx in range(SS):
                    total += pixels[row + sx]
            out[y * SIZE + x] = total // step
    return out


def encode_png(mask: bytearray) -> bytes:
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filter type 0
        for x in range(SIZE):
            a = mask[y * SIZE + x]
            if a == 0:
                raw.extend((0, 0, 0, 0))
                continue
            # Vertical gradient: #46e0c0 -> #12a88c
            t = y / (SIZE - 1)
            r = int(0x46 + (0x12 - 0x46) * t)
            g = int(0xE0 + (0xA8 - 0xE0) * t)
            b = int(0xC0 + (0x8C - 0xC0) * t)
            raw.extend((r, g, b, a))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    target = Path(__file__).resolve().parents[1] / "frontend" / "src-tauri" / "icons"
    target.mkdir(parents=True, exist_ok=True)
    output = target / "source.png"
    output.write_bytes(encode_png(build_pixels()))
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
