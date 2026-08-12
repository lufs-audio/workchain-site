# workchain-site

The project site for [LUFS Workchain](https://github.com/lufs-audio/workchain) —
an audio processing runbook for sound designers and their agents.

Canonical URL: `https://workchain.lufs.audio/`

## Running it

There is no build step and there are no dependencies. Open `index.html`, or serve
the directory:

```bash
python3 -m http.server 8000     # then http://localhost:8000
```

Both work. The hero's mask is inlined as a data URI specifically so that a
`file://` checkout still renders — reading pixels from an externally-referenced
image taints the canvas and would throw.

## Layout

```
index.html                        the whole page: markup, styles, page scripts
assets/engine.js                  the textmode hero
assets/logo-outline-mask.png      the mark's outline, as a coverage mask
assets/vh-workchain-ring.svg      the lufs-vh verification seal
assets/favicon.svg                32x32, charcoal ground
```

## The hero

It is a live browser port of the `textmode` process from
`amacher-visual-process`, masked to the outline of the LUFS synth mark. The field
is evaluated every frame rather than replayed from pre-baked frames, so what
ships is the process rather than a recording of it — the whole page is about
70 KB.

Low-res and hi-res coexist through a **4x4 Bayer ordered dither**: the field is
computed in floats at continuous time, then quantised to the 15-step density
ramp. A cell sitting between two ramp steps resolves upward only where the dither
threshold passes, so a gradient crossing the grid reads as sub-cell motion.
Ordered rather than random keeps the pattern stable frame to frame, so it
gradates without shimmering.

The ramp, the field formula, the colour mapping and the seeded PRNG
(splitmix32 → sfc32) all match the registry's process, so seed `909` produces the
same field here as in the offline renderer.

Motion is disabled under `prefers-reduced-motion` (a single settled frame is
painted instead), and the loop pauses off-screen and on window blur.

### Regenerating the mask

`assets/logo-outline-mask.png` is derived from the synth mark's alpha channel:

1. Rasterise the mark to ~1000px wide on a transparent ground.
2. **Pad the alpha with transparent margin** before anything else. The device
   body's outer edge sits flush against the artwork's bounding box; without the
   pad, the next step clips there and the outer frame never appears.
3. Take the morphological gradient — dilate minus erode, radius ~9 — to get
   outlines rather than filled shapes.
4. Downsample to ~128px wide with **area averaging**, so a stroke a pixel or two
   wide becomes real coverage in a cell rather than a hairline. Normalise to the
   full 0–255 range.

Three things the sampler depends on, all easy to get wrong:

- The letterbox fit uses the stage's **pixel** aspect, not its cell aspect.
  Character cells are about 1.4x taller than they are wide, and fitting in cell
  units squashes the mark.
- Each cell takes a **2x2 supersample**. A single tap lands between the outline's
  strokes as often as on them.
- The field's floor is **lifted** before it modulates the mask, so a trough
  dims the mark without erasing whole strokes of it.

## The footer seal

`assets/vh-workchain-ring.svg` is a real `lufs-vh` verification mark, not
decoration — rendered by the `lufs-audio/visual-hashes` CLI at
ring-68 / scope / lufs-spectrum, transparent so it composites on any ground.

```
payload   https://workchain.lufs.audio/
sha256    a47377ce86d1fc938b6a0f041a20b2e4ae3f373cd355531fb10a0787ebe74572
carried   a47377ce86d1fc938b6a0f041a20
```

It attests at exit 0 against that payload and is correctly rejected against the
repository URL and against the same URL without its trailing slash — the slash is
load-bearing. **If the canonical URL ever changes, re-render the mark; do not
patch the file, and never hand-draw a substitute.** A lookalike fails `attest`,
which is the entire point of having a seal.

## Deployment

Host-neutral static output, per the `website-portability` doc suite in
`agent-knowledge`. Nothing here assumes a particular host, and all asset paths
are relative.
