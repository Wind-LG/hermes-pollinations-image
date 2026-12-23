"""Deterministic check that a render carries no Pollinations wordmark.

The wordmark is white glyphs with a dark outline in the bottom-right corner.
Count bright pixels with a sharp transition to a darker neighbour in the bottom
rows of the right side; a clean crop leaves no such transitions.

usage: python verify_no_watermark.py IMG [IMG...]
exit 0 = all clean, 2 = at least one still shows the wordmark pattern.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

BRIGHT = 200
EDGE = 70
BOTTOM_ROWS = 20
RIGHT_SHARE = 0.45


def watermark_edges(path: Path) -> tuple[int, int, list[int]]:
    im = Image.open(path).convert("L")
    W, H = im.size
    x0 = int(W * (1 - RIGHT_SHARE))
    y0 = max(0, H - BOTTOM_ROWS)
    roi = im.crop((x0, y0, W, H))
    rw, rh = roi.size
    px = roi.tobytes()  # bytes index as ints; avoids Pillow stub typing noise
    counts = []
    for y in range(rh):
        row = y * rw
        counts.append(sum(
            1 for x in range(1, rw)
            if px[row + x] > BRIGHT and abs(px[row + x] - px[row + x - 1]) > EDGE
        ))
    return W, H, counts


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: verify_no_watermark.py IMG [IMG...]", file=sys.stderr)
        return 1
    worst = 0
    for name in argv:
        path = Path(name)
        if not path.is_file():
            print(f"{name}: missing")
            worst = max(worst, 2)
            continue
        W, H, counts = watermark_edges(path)
        clean = sum(counts) == 0
        print(f"{path.name}: {W}x{H}  bottom-edge transitions={counts}  "
              f"{'CLEAN' if clean else 'WATERMARK PRESENT'}")
        if not clean:
            worst = 2
    return worst


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
