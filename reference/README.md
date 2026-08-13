# reference

Design studies behind the hero. Nothing here is loaded by the site — it is the
record of how the shipped look was arrived at, and the means to re-derive it.

## What shipped

**`masks/mask-full.png`** — the synth mark with its parts filled solid: the
oscilloscope wave, the wire, the four squares, and the frame as a solid band.
Outside the mark nothing draws, so the device still sits in space.

`make-masks.py` regenerates it byte-identically from `synth.svg`.

## How the decision went

Six variants were explored. All of them run the same field, seed, density ramp
and dither — the only thing that changes is which parts of the mark the animated
field is allowed into.

| variant | mask ink | what it is | outcome |
|---|---|---|---|
| `outline` | 22% | every shape traced as a contour | the original shipped look |
| `filled` | 59% | every shape solid, body included | rejected — filling the body inverts figure and ground, so the *surround* becomes the ink and the panels become holes. The dominant read is "a rectangle", not "the synth" |
| `panels` | 51% | panels solid, shapes punched out as voids | rejected — technically the logo's own figure/ground (light panels, dark shapes), but at glyph resolution a void parses worse than a solid, so the wave becomes a gap you have to work to see |
| `shapes` | 28% | shapes solid, frame traced | close, but the outer frame was missing (see below) |
| `shapesframe` | 28% | shapes solid, frame traced, frame restored | the runner-up. Lighter and more delicate |
| **`full`** | **37%** | **shapes solid, frame as a band, interiors crisped** | **shipped** |

`full` won because a traced line describes an edge while a band has mass, and the
synth is a physical object — the band is what makes it read as a *device* rather
than a diagram. It also gives the hero enough weight to hold the top of the page,
and since the ground stays empty it doesn't compete with the headline.

`fill-study.html` is the review artifact for the final pair, live and animating
side by side with measured coverage. Open it directly; it needs no server.

## The bug worth remembering

The outer frame went missing twice, and both times for the same reason: the
device body's outer edge sits flush against the artwork's bounding box, so a
morphological dilate/erode taken *before* padding clips at the image border and
the outer rectangle never enters the mask at all. It renders as two floating
panels with nothing enclosing them.

**Always pad the alpha before any morphological operation on this artwork.**
`make-masks.py` does, and says so at the top.

Two neighbouring traps are documented in that file as well: downsample with area
averaging rather than point sampling, or a one-pixel stroke becomes a hairline the
sampler misses; and crisp the interiors of a filled variant, because area
averaging leaves a soft fringe whose cells land on the density ramp's first two
entries — both of which are spaces, so they draw nothing. That fringe *is* the
"empty space" inside a shape that a fill is meant to remove.

## Shaping

The mask decides *where*; three numbers in `assets/engine.js` decide *how much*.

| | `boost` | `lift` | note |
|---|---|---|---|
| outline / shapesframe | 1.90 | 0.45 | a thin stroke needs its floor lifted, or a field trough erases the stroke entirely rather than dimming it |
| **full** (shipped) | **1.05** | **0.42** | the mask is already solid, so no boost is needed; `lift` is set so that even at a field trough the ramp index stays at 4.1 — above the two blank slots, which is what guarantees no gap inside the logo |

Those figures were solved numerically rather than eyeballed.
