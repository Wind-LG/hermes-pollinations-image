"""Strip the pollinations.ai watermark by cropping the band that carries it.

The keyless Pollinations route burns "⬢ pollinations.ai" into the bottom-right
corner.  Two things are measured facts, not guesses:

  * the glyphs sit ~3px from the right edge and their top edge is 30-31px above
    the bottom edge, at every output size the free route serves (verified on
    512x512 and 768x768);
  * the artwork itself is rendered slightly differently per size, so template
    matching is only trusted as a refinement (high threshold), never as the
    only path.

So: crop the bottom band (deterministic), and when the template match is very
confident, crop exactly at the detected glyph top instead (a few pixels tighter).

usage
    python dewatermark.py IN [-o OUT] [--keep-size] [--pad N] [--pixels N]
                              [--percent P] [--dry-run] [--force]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "assets" / "watermark_template.png"

BAND_PX = 34          # measured: glyph top is <=31px above the bottom edge
BAND_PCT = 0.03       # safety floor for tall images
ROI_H = 46            # rows scanned up from the bottom
ROI_W = 380           # columns scanned in from the right
CONFIDENT = 0.75      # ncc needed before a detected top edge is trusted
SCALES = [round(0.70 + 0.05 * i, 2) for i in range(0, 17)]   # 0.70 .. 1.50


def _gray(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("L"), dtype=np.float64)


def _ncc(roi: np.ndarray, tpl: np.ndarray) -> tuple[float, int, int]:
    """Best normalised cross-correlation of tpl over roi -> (score, y, x)."""
    from numpy.lib.stride_tricks import sliding_window_view

    h, w = roi.shape
    th, tw = tpl.shape
    if th > h or tw > w:
        return -1.0, 0, 0

    tz = tpl - tpl.mean()
    t_norm = float(np.sqrt((tz * tz).sum()))
    if t_norm < 1e-6:
        return -1.0, 0, 0

    win = sliding_window_view(roi, (th, tw))
    n = th * tw
    rows = win.reshape(-1, n)
    s1 = rows.sum(1)
    s2 = (rows * rows).sum(1)
    var = np.maximum(s2 - s1 * s1 / n, 1e-9)
    score = (rows @ tz.ravel()) / (np.sqrt(var) * t_norm)
    i = int(np.argmax(score))
    y, x = divmod(i, win.shape[1])
    return float(score[i]), int(y), int(x)


def locate(img: np.ndarray) -> tuple[float, float, int, int]:
    """Best watermark hit in the bottom-right band -> (score, scale, x, y)."""
    h, w = img.shape
    y0 = max(0, h - ROI_H)
    x0 = max(0, w - ROI_W)
    roi = img[y0:, x0:]

    if not TEMPLATE.exists():
        return -1.0, 1.0, 0, 0

    base = _gray(TEMPLATE)
    best = (-2.0, 1.0, 0, 0)
    for s in SCALES:
        tw, th = max(3, round(base.shape[1] * s)), max(3, round(base.shape[0] * s))
        tpl = np.asarray(
            Image.fromarray(base.astype(np.uint8)).resize((tw, th), Image.LANCZOS),
            dtype=np.float64,
        )
        sc, ty, tx = _ncc(roi, tpl)
        if sc > best[0]:
            best = (sc, s, x0 + tx, y0 + ty)
    return best


def strip(src: Path, dst: Path, pad: int, pixels: int | None, percent: float | None,
          keep_size: bool, dry_run: bool, force: bool) -> int:
    img = Image.open(src)
    W, H = img.size

    if pixels is not None:
        cut, how, score = max(1, H - pixels), f"manual {pixels}px", -1.0
    elif percent is not None:
        cut, how, score = max(1, round(H * (1 - percent / 100))), f"manual {percent}%", -1.0
    else:
        score, scale, x, y = locate(np.asarray(img.convert("L"), dtype=np.float64))
        geometric = H - max(BAND_PX, math.ceil(H * BAND_PCT))
        if score >= CONFIDENT and y - pad > H * 0.5:
            cut, how = y - pad, f"matched (score={score:.2f}, scale={scale})"
        else:
            cut = geometric
            how = (f"band (template score {score:.2f} < {CONFIDENT}, "
                   f"geometric {H - geometric}px)")

    if cut >= H:
        print(f"{src.name}: nothing to crop", file=sys.stderr)
        return 2
    if (H - cut) / H > 0.15 and not force:
        print(f"{src.name}: refusing — that would drop {(H - cut) / H * 100:.0f}% of the "
              f"image (use --force)", file=sys.stderr)
        return 4

    print(f"{src.name}: {W}x{H} via {how} -> crop bottom {H - cut}px "
          f"({(H - cut) / H * 100:.1f}%), result {W}x{cut}")
    if dry_run:
        return 0

    out = img.crop((0, 0, W, cut))
    if keep_size:
        out = out.resize((W, H), Image.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, quality=95, subsampling=0)
    print(f"  -> {dst}")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Crop the pollinations.ai watermark off.")
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("-o", "--output", help="output file (single input only)")
    ap.add_argument("--suffix", default="_clean", help="appended to the stem (default _clean)")
    ap.add_argument("--pad", type=int, default=4, help="px kept above the glyphs (default 4)")
    ap.add_argument("--pixels", type=int, help="keep only the top N px (overrides everything)")
    ap.add_argument("--percent", type=float, help="crop this %% off the bottom")
    ap.add_argument("--keep-size", action="store_true", help="rescale back to WxH after cropping")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="allow crops over 15%% of the height")
    a = ap.parse_args(argv)

    rc = 0
    for name in a.inputs:
        src = Path(name)
        if not src.is_file():
            print(f"{name}: no such file", file=sys.stderr)
            rc = max(rc, 1)
            continue
        dst = Path(a.output) if a.output else src.with_name(src.stem + a.suffix + src.suffix)
        rc = max(rc, strip(src, dst, a.pad, a.pixels, a.percent, a.keep_size, a.dry_run, a.force))
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
