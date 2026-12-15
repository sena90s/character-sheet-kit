# Silhouette Light Engine

[日本語](README.ja.md) · [Changelog](CHANGELOG.md) · [Original Character Sheet Kit](https://github.com/sena90s/character-sheet-kit/tree/archive/character-sheet-kit)

A local Python compositor for illustrations. Shift a translucent white copy of the silhouette toward the light and a dark copy away from it. A thin rim separates the foreground from both bands. The core uses Pillow and NumPy.

## Illustration comparison

![The same illustration shown as the original, with a 70% dark band, with a 100% dark band, and with a glowing white outline](examples/illustration-comparison.jpg)

The three processed panels use the same foreground mask and upper-right light angle (−30°). The 70% black band lets the room texture show through. At 100% opacity, the solid part of the band covers the background. The glow panel keeps a 30% black band and combines two outline renders: a thin, sharp white rim over a wider, blurred rim.

## Try it locally

![Synthetic star on a grid, first unmodified, then lit from the upper right and lower left](examples/comparison.png)

The grid stays visible through both bands. The same synthetic foreground appears in all three panels. Opaque foreground pixels stay unchanged. Semi-transparent edges blend with the layers beneath them.

From a checkout with Python 3.12 in a virtual environment, run these commands once. The demo creates three files in `examples/output/`. Use fresh paths for all outputs.

```sh
python -m pip install .
python examples/demo.py
silhouette-light apply examples/output/shape.png --background examples/output/grid.png --out result.png --layers-dir layers
```

Open `result.png` or use `layers/transparent.png` over a different background. The layer directory also contains character, outline, bright, dark, shadow and composite PNGs.

### WebP to JPEG

```sh
silhouette-light apply character.webp --dark-opacity 0.5 --out result.jpg
```

The CLI composites the bands before encoding `.jpg` or `.jpeg` output. Remaining transparency is filled with white unless you provide an opaque background. Use PNG output to retain transparency and avoid JPEG compression. For an already flattened WebP, supply `--mask mask.png` or use the optional `--auto-mask` described below.

## Control the light

Angles follow image coordinates. Right is 0°, down is 90° and the default −30° points up and right. Widths and distances scale with canvas width.

| Layer | Opacity | Geometry |
| --- | ---: | --- |
| White outline | 55% | 0.45% wide |
| Highlight | 60% | 1.2% toward light |
| Dark band | 50% | 5.2% away from light |

```sh
silhouette-light apply examples/output/shape.png --light-angle 150 --outline-variable --outline-dark-side --dark-color auto --save-preset look.json --out alternate.png
silhouette-light apply --help
```

Use `--preset look.json` to reuse settings. Variable width emphasizes concavities and narrows tips. The adaptive dark band uses the dominant foreground color, which can itself be light.

## Animate the light

Use a transparent still or a directory of aligned, lexically sorted RGBA PNGs. A JSON timeline sets the light angles on zero-based frames. The engine follows the shortest turn and holds the first or last angle outside the keyed range. A still defaults to 48 frames. Use `--frames` to change it. With a PNG sequence, the source frame count determines the output.

```sh
python examples/animate_demo.py demo-input
silhouette-light animate demo-input/character.png --timeline demo-input/light.json --out-dir demo-frames
# Optional: add --preview demo.mp4 to a render with a fresh output directory.
# MP4 previews use an opaque matte and require FFmpeg with libx264.
```

The timeline keys are `keyframes` (for example `[{"frame":0,"angle":-135},{"frame":47,"angle":45}]`), optional `easing` (`smooth` or `linear`) and optional `shadows`. A shadow entry uses `caster` and `receiver` grayscale image paths relative to the timeline, `distance` in pixels, optional `opacity` (0–1) and optional `blur` in pixels. White mask pixels participate and black pixels do not. For example, use fringe as a caster and the exposed forehead as a receiver. The engine shifts the caster away from the light and only darkens fully opaque character pixels inside the receiver. Separate layers can describe chin → neck or skirt hem → legs.

Internal masks and `--neutral-base` are for **still artwork**. A neutral base is a separately prepared PNG with the same size and alpha as the original, but weaker direction-specific baked shadows. The engine does not remove baked shadows, estimate depth, or track masks on a moving character. Transparent PNG frames are the master output; use `--matte '#d0d1d9'` to choose a background for the optional MP4. Existing outputs are never overwritten.

### Flat-floor projection

For a foot-anchored shadow, add a `floor_shadow` object to the timeline. It is
off when omitted and works with a transparent still or an aligned RGBA
sequence. The shadow is projected opposite the light angle and composited
behind the character and other effects. It replaces the older preset's
shifted shadow when this option is present; it does not change `apply --shadow`.

```json
{
  "keyframes": [{"frame": 0, "angle": -145}, {"frame": 20, "angle": -35}],
  "floor_shadow": {
    "length_keyframes": [{"frame": 0, "length": 0.30}, {"frame": 47, "length": 0.80}],
    "opacity": 0.36,
    "blur": 2
  }
}
```

Use fixed `length` (default 0.45) **or** `length_keyframes` to animate it
separately from the light direction. Length is measured in character heights
(0–3, with 0 hiding the shadow); depth is foreshortened in the image.
`opacity` is 0–1 (default 0.27), and `blur` is 0–50 px (default 2).
The default contact row is the bottom of each frame's visible character;
for a stable baseline, set `contact_y` to a zero-based row inside the canvas.
Keep room around the figure: shadows do not extend the output canvas.

```sh
python examples/floor_demo.py floor-input
silhouette-light animate floor-input/character.png --timeline floor-input/floor.json --preset floor-input/floor-only.json --out-dir floor-frames
```

This is a flat-plane effect on prepared transparent art, not video
segmentation, old-shadow removal, or projection onto stairs, walls or objects.

## Python

```python
from silhouette_light import Settings, render

layers = render("examples/output/shape.png", settings=Settings(light_angle=-30))
with open("foreground.png", "xb") as output:
    layers["transparent"].save(output, "PNG")
```

## Masks and limits

Prefer a transparent PNG/WebP or a same-size grayscale `--mask` with white foreground. Explicit masks take priority. Color keys can erase matching clothing or highlights. Backgrounds resize to the foreground canvas.

For a flattened image, optionally install `python -m pip install ".[segment]"` and use `--auto-mask --save-mask mask.png`. The first run downloads model weights through rembg. Check model terms before use. The default is `isnet-anime`. Try `--auto-mask-model isnet-general-use` for photos. Small components are cleaned automatically unless you pass `--no-mask-cleanup`. Fine tips can disappear, existing effects can enter the mask, and groups share one silhouette.

## Development

Run `python -m unittest discover -v`. Core tests use synthetic shapes. The optional real-model test requires the segment extra and `SILHOUETTE_TEST_AUTO_MASK=1`. Report issues with a reproducible synthetic input and your Python and package versions.

[MIT license](LICENSE). The previous browser organizer is preserved in the archive linked above.
