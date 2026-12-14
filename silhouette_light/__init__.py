"""Light-linked outline decoration by compositing (never redraws).

From the character mask this builds a translucent white outline, a white
silhouette shifted toward the light and a black silhouette shifted away
from it.  Composite order, back to front: background, floor shadow, dark
band, bright band, outline, character.  ``light_angle`` is degrees toward
the light in image coordinates (x right, y down): -45 = upper right, so
bright moves right/up and dark moves left/down.  Offsets are fractions of
image width unless explicit pixel ``*_xy`` pairs are given.
Requires only Pillow and NumPy.
"""
from __future__ import annotations
import json, math
from dataclasses import asdict, dataclass, fields
from pathlib import Path
import numpy as np
from PIL import Image, ImageColor, ImageFilter

__all__ = ["Settings", "render", "load_preset", "save_preset",
           "dominant_color"]
__version__ = "0.2.0"
OVERLAP_MODES = ("normal", "dark-on-top", "bright-only", "dark-only")

@dataclass
class Settings:
    # Defaults match both bundled presets.
    light_angle: float = -30.0
    outline_enabled: bool = True
    outline_opacity: float = 0.55
    outline_width_ratio: float = 0.0045
    outline_blur: float = 0.0
    # Curvature-variable outline width:
    # concave parts up to +60% wider, convex tips down to -40%.
    outline_variable: bool = False
    # Additionally strengthen the outline on the dark-band side
    outline_dark_side: bool = False
    bright_enabled: bool = True
    bright_opacity: float = 0.60
    bright_offset_ratio: float = 0.012
    bright_xy: tuple[int, int] | None = None
    bright_blur: float = 0.0
    dark_enabled: bool = True
    # Band colour: "#000000" (standard black), any "#rrggbb", or "auto"
    # for the character's dominant colour used as-is.
    dark_color: str = "#000000"
    dark_opacity: float = 0.50
    dark_offset_ratio: float = 0.052
    dark_xy: tuple[int, int] | None = None
    dark_blur: float = 0.0
    shadow_enabled: bool = False
    shadow_opacity: float = 0.18
    shadow_blur: float = 6.0
    overlap: str = "normal"
    key_tolerance: int = 24

    def validate(self) -> None:
        if self.overlap not in OVERLAP_MODES:
            raise ValueError(f"overlap must be one of {OVERLAP_MODES}")
        for n in ("outline", "bright", "dark", "shadow"):
            if not 0.0 <= getattr(self, n + "_opacity") <= 1.0:
                raise ValueError(f"{n}_opacity must be within 0..1")
        if self.dark_color != "auto":
            try:
                ImageColor.getrgb(self.dark_color)
            except (ValueError, AttributeError) as exc:
                raise ValueError(
                    "dark_color must be 'auto' or a colour like "
                    "'#000000'") from exc

def load_preset(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    unknown = set(data) - {f.name for f in fields(Settings)}
    if unknown:
        raise ValueError(f"unknown preset keys: {sorted(unknown)}")
    for k in ("bright_xy", "dark_xy"):
        if data.get(k) is not None:
            data[k] = tuple(data[k])
    return Settings(**data)

def save_preset(settings, path):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(asdict(settings), stream, ensure_ascii=False, indent=2)
        stream.write("\n")

def _mask(char, mask, key, tolerance):
    if mask is not None:
        m = mask.convert("L") if isinstance(mask, Image.Image) \
            else Image.open(mask).convert("L")
        if m.size != char.size:
            raise ValueError("mask size must match character size")
        return m
    if key is not None:
        rgb = np.asarray(char.convert("RGB")).astype(np.int16)
        dist = np.abs(rgb - np.array(ImageColor.getrgb(key),
                                     dtype=np.int16)).max(axis=2)
        return Image.fromarray(
            np.where(dist <= tolerance, 0, 255).astype(np.uint8), "L")
    if char.mode in ("RGBA", "LA", "PA") or "transparency" in char.info:
        return char.convert("RGBA").getchannel("A")
    return Image.new("L", char.size, 255)

def _offset(s, kind, width):
    explicit = getattr(s, kind + "_xy")
    if explicit is not None:
        return int(explicit[0]), int(explicit[1])
    ratio = getattr(s, kind + "_offset_ratio")
    rad, sign = math.radians(s.light_angle), 1 if kind == "bright" else -1
    return (round(sign * ratio * width * math.cos(rad)),
            round(sign * ratio * width * math.sin(rad)))

def dominant_color(character, mask=None):
    """Most common colour of the character, as an ``(r, g, b)`` tuple.

    Pixels are counted in 32-step colour bins over the masked (opaque)
    area; the result is the mean of the pixels in the largest bin.
    """
    char = character if isinstance(character, Image.Image) \
        else Image.open(character)
    char.load()
    m = _mask(char, mask, None, Settings().key_tolerance)
    rgb = np.asarray(char.convert("RGB")).astype(np.int32)
    pixels = rgb[np.asarray(m) > 200]
    if len(pixels) == 0:
        return (0, 0, 0)
    bins = (pixels // 32) * 32 + 16
    keys, counts = np.unique(bins, axis=0, return_counts=True)
    top = keys[counts.argmax()]
    near = pixels[np.all(np.abs(pixels - top) <= 32, axis=1)]
    return tuple(int(v) for v in near.mean(axis=0))


def _silhouette(mask, colour, opacity, xy, blur):
    if isinstance(colour, int):
        colour = (colour,) * 3
    layer = Image.new("RGBA", mask.size, tuple(colour) + (0,))
    alpha = np.asarray(mask).astype(np.float32) * opacity
    layer.putalpha(Image.fromarray(alpha.astype(np.uint8), "L"))
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    canvas = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    canvas.alpha_composite(layer, xy)
    return canvas

def _outline(mask, s):
    base = mask.width * s.outline_width_ratio
    if s.outline_variable or s.outline_dark_side:
        # Local mask density proxies curvature: a straight edge is ~0.5,
        # a concave bay higher, a convex tip lower.  Width scales by
        # +60% (concave) to -40% (convex); distance bands come from
        # successive dilations, so no dependency beyond Pillow/NumPy.
        alpha = np.asarray(mask).astype(np.float32) / 255.0
        density = np.asarray(
            mask.filter(ImageFilter.GaussianBlur(max(base * 2, 0.5)))
        ).astype(np.float32) / 255.0
        mod = np.clip((density - 0.5) * 2.0, -0.40, 0.60) \
            if s.outline_variable else np.zeros_like(density)
        if s.outline_dark_side:
            # Outward normal from the density gradient; +1 where the
            # outline faces the dark-band direction, -1 opposite.
            gy, gx = np.gradient(density)
            norm = np.maximum(np.hypot(gx, gy), 1e-6)
            rad = math.radians(s.light_angle)
            side = (-gx / norm) * (-math.cos(rad)) \
                + (-gy / norm) * (-math.sin(rad))
            mod = np.clip(mod + np.clip(side * 0.45, -0.30, 0.45),
                          -0.50, 0.80)
        width = base * (1.0 + mod)
        dist = np.full(mask.size[::-1], 1e9, dtype=np.float32)
        grown = Image.fromarray((alpha >= 0.5).astype(np.uint8) * 255, "L")
        for step in range(1, int(np.ceil(base * 1.8)) + 2):
            grown = grown.filter(ImageFilter.MaxFilter(3))
            newly = (np.asarray(grown) > 0) & (dist > 1e8)
            dist[newly] = step - 0.5
        ring = np.clip(width - dist + 0.5, 0, 1) * (alpha < 0.5) * 255
    else:
        grown = mask
        for _ in range(max(1, round(base))):
            grown = grown.filter(ImageFilter.MaxFilter(3))
        ring = np.clip(np.asarray(grown, dtype=np.int16)
                       - np.asarray(mask, dtype=np.int16), 0, 255)
    layer = Image.new("RGBA", mask.size, (255, 255, 255, 0))
    layer.putalpha(Image.fromarray(
        (ring * s.outline_opacity).astype(np.uint8), "L"))
    if s.outline_blur:
        layer = layer.filter(ImageFilter.GaussianBlur(s.outline_blur))
    return layer

def _erase(top, under):
    a = np.asarray(top.getchannel("A"), dtype=np.float32) / 255.0
    arr = np.asarray(under).astype(np.float32)
    arr[:, :, 3] *= 1.0 - a
    return Image.fromarray(arr.astype(np.uint8), "RGBA")

def render(character, background=None, settings=None, mask=None, key=None):
    """Return layer dict; character pixels are copied, never modified.

    Keys: character, outline, bright, dark, shadow, transparent
    (decorations + character on transparency), composite (over the
    background if given, otherwise equal to transparent).
    """
    s = settings or Settings()
    s.validate()
    char = character if isinstance(character, Image.Image) \
        else Image.open(character)
    char.load()
    m = _mask(char, mask, key, s.key_tolerance)
    body = char.convert("RGB").convert("RGBA")
    body.putalpha(m)
    empty = Image.new("RGBA", char.size, (0, 0, 0, 0))
    bright = _silhouette(m, 255, s.bright_opacity,
                         _offset(s, "bright", char.width), s.bright_blur) \
        if s.bright_enabled else empty.copy()
    dark_colour = dominant_color(char, m) if s.dark_color == "auto" \
        else ImageColor.getrgb(s.dark_color)
    dark = _silhouette(m, dark_colour, s.dark_opacity,
                       _offset(s, "dark", char.width), s.dark_blur) \
        if s.dark_enabled else empty.copy()
    if s.overlap == "bright-only":
        dark = _erase(bright, dark)
    elif s.overlap == "dark-only":
        bright = _erase(dark, bright)
    outline = _outline(m, s) if s.outline_enabled else empty.copy()
    if s.shadow_enabled:
        dx, dy = _offset(s, "dark", char.width)
        shadow = _silhouette(m, 0, s.shadow_opacity,
                             (round(dx * 1.5), round(dy * 1.5)),
                             s.shadow_blur)
    else:
        shadow = empty.copy()
    transparent = empty.copy()
    order = [shadow, bright, dark] if s.overlap == "dark-on-top" \
        else [shadow, dark, bright]
    for layer in [*order, outline, body]:
        transparent.alpha_composite(layer)
    if background is not None:
        bg = background if isinstance(background, Image.Image) \
            else Image.open(background)
        if bg.size != char.size:
            bg = bg.convert("RGB").resize(char.size)
        composite = bg.convert("RGBA")
        composite.alpha_composite(transparent)
    else:
        composite = transparent.copy()
    return {"character": body, "outline": outline, "bright": bright,
            "dark": dark, "shadow": shadow,
            "transparent": transparent, "composite": composite}
