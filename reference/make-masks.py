#!/usr/bin/env python3
"""Regenerate the hero's coverage masks from the synth mark.

    python3 make-masks.py            # writes masks/mask-*.png
    pip install pillow cairosvg      # the only dependencies

The hero draws a character grid and uses a greyscale PNG as a coverage mask: the
value in each mask pixel decides how much of the animated field is allowed into
that cell. This script produces every variant explored in the study, so the
shipped look can be re-derived rather than trusted.

`mask-full.png` is the one the site ships.

────────────────────────────────────────────────────────────────────────────────
THREE RULES THAT ARE EASY TO GET WRONG
Each of these cost a real debugging cycle. They are why this script exists.

1. PAD THE ALPHA BEFORE ANY MORPHOLOGICAL OPERATION.
   The device body's outer edge sits flush against the artwork's bounding box.
   A dilate/erode taken before padding clips at the image border, and the outer
   frame silently vanishes from the mask — the mark renders as two floating
   panels with nothing enclosing them. This bug shipped once and came back in
   the study script afterwards.

2. DOWNSAMPLE WITH AREA AVERAGING (Image.BOX), NEVER POINT SAMPLING.
   A stroke one or two pixels wide is a hairline that a point sampler misses as
   often as it hits, so the mark reads as a sparse scatter instead of a line.
   Area averaging turns a thin stroke into real partial coverage in a cell.
   The renderer additionally supersamples 2x2 per cell for the same reason.

3. CRISP THE INTERIORS FOR THE FILLED VARIANTS.
   Area averaging leaves a soft fringe. Those part-covered cells are exactly the
   ones whose ramp index falls into the density ramp's first two entries — both
   of which are spaces — so they draw nothing. That fringe is the "empty space"
   inside shapes that a fill is supposed to remove.
────────────────────────────────────────────────────────────────────────────────

The mark's anatomy, established by rendering each SVG element on its own:

    el0..el3   the four colour squares      (lower panel)
    el4        the BODY SLAB                48% ink, full-canvas bbox, with the
                                            two panel windows knocked out as
                                            holes — so the "white panels" seen
                                            in a viewer are those holes
    el5        the oscilloscope wave        (upper panel)
    el6        the circle                   (upper panel)
"""

import base64
import os
import re

import cairosvg
from PIL import Image, ImageChops, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SVG = os.path.join(HERE, "synth.svg")
OUT = os.path.join(HERE, "masks")

WORK = 1000          # working width, px
PAD = 26             # transparent margin added before any morphological op
MASK_W = 128         # final mask width — roughly one pixel per grid cell
OUTLINE_R = 9        # dilate/erode kernel for a traced contour
BAND_R = 45          # erode kernel for the frame-as-a-band
CRISP = 2.4          # gain that pushes partial coverage up to solid


def elements():
    src = open(SVG).read()
    view_box = re.search(r'viewBox="([^"]+)"', src).group(1)
    defs = re.search(r"<defs>.*?</defs>", src, re.S).group(0)
    els = re.findall(r"<(?:path|circle)\b[^>]*?/>", src, re.S)
    if len(els) != 7:
        raise SystemExit(f"expected 7 drawable elements, found {len(els)}")
    return view_box, defs, els


def alpha(view_box, defs, parts):
    """Rasterise a subset of the artwork and return its alpha channel."""
    doc = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">'
           f'{defs}{"".join(parts)}</svg>')
    tmp = os.path.join(OUT, ".tmp.png")
    cairosvg.svg2png(bytestring=doc.encode(), write_to=tmp,
                     output_width=WORK, background_color=None)
    a = Image.open(tmp).convert("RGBA").split()[3]
    os.remove(tmp)
    return a


def pad(a):
    """RULE 1 — margin first, so a later dilate/erode cannot clip at the edge."""
    p = Image.new("L", (a.size[0] + PAD * 2, a.size[1] + PAD * 2), 0)
    p.paste(a, (PAD, PAD))
    return p


def outline(a, r=OUTLINE_R):
    """Morphological gradient: a traced contour of every shape."""
    return ImageChops.difference(a.filter(ImageFilter.MaxFilter(r)),
                                 a.filter(ImageFilter.MinFilter(r)))


def band(a, r=BAND_R):
    """The frame as DRAWN rather than traced: a solid band along every edge,
    the outer perimeter and both panel borders."""
    return ImageChops.subtract(a, a.filter(ImageFilter.MinFilter(r)))


def write(img, name, crisp=1.0):
    """RULE 2 — area-average down. RULE 3 — optionally crisp the interiors."""
    h = int(MASK_W * img.size[1] / img.size[0])
    m = img.resize((MASK_W, h), Image.BOX)
    lo, hi = m.getextrema()
    m = m.point(lambda v: 0 if hi == lo else min(255, int(255 * (v - lo) / (hi - lo))))
    if crisp != 1.0:
        m = m.point(lambda v: min(255, int(v * crisp)))
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"mask-{name}.png")
    m.convert("L").save(path, optimize=True)
    px = list(m.getdata())
    ink = 100 * sum(1 for v in px if v > 10) / len(px)
    solid = 100 * sum(1 for v in px if v > 200) / len(px)
    print(f"  mask-{name:<12} {MASK_W}x{h}  {os.path.getsize(path):>5,} B"
          f"   ink {ink:4.1f}%   solid {solid:4.1f}%")
    return path


def main():
    view_box, defs, els = elements()
    squares, body, wave, circle = els[0:4], els[4], els[5], els[6]
    shapes = squares + [wave, circle]

    all_p = pad(alpha(view_box, defs, els))
    body_p = pad(alpha(view_box, defs, [body]))
    shapes_p = pad(alpha(view_box, defs, shapes))

    print("variants:")
    # the four explored first
    write(outline(all_p), "outline")                                  # traced everything
    write(all_p, "filled")                                            # every shape solid
    write(ImageChops.lighter(shapes_p, outline(body_p)), "shapes")     # shapes solid, frame traced
    write(ImageChops.subtract(ImageChops.invert(body_p), shapes_p), "panels")

    # the two finalists
    write(ImageChops.lighter(shapes_p, outline(body_p)), "shapesframe")
    write(ImageChops.lighter(shapes_p, band(body_p)), "full", crisp=CRISP)

    full = os.path.join(OUT, "mask-full.png")
    b64 = base64.b64encode(open(full, "rb").read()).decode()
    print(f"\nshipped: mask-full.png  ({len(b64)} base64 chars)")
    print("Inline that as the data URI in index.html; the same file also lives at")
    print("assets/logo-outline-mask.png as the committed source of truth.")


if __name__ == "__main__":
    main()
