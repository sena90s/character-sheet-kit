"""Foot-anchored projection onto a flat screen-space floor."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageFilter


def checked_number(value, field, maximum):
    if (type(value) not in (int, float) or not 0 <= value <= maximum
            or not math.isfinite(value)):
        raise ValueError(f"floor shadow {field} must be between 0 and {maximum}")
    return value


def project_floor_shadow(alpha, light_angle, *, length=.45, opacity=.27, blur=2.0,
                         contact_y=None):
    """Return a black RGBA shadow layer, clipped to the unchanged input canvas.

    Alpha is the supplied silhouette, not a mask inferred from the colors.
    Length is relative to the silhouette height; vertical travel is
    foreshortened. The bottom contact row does not move with the light.
    """
    checked_number(length, "length", 3)
    checked_number(opacity, "opacity", 1)
    checked_number(blur, "blur", 50)
    if type(light_angle) not in (int, float) or not math.isfinite(light_angle):
        raise ValueError("floor shadow needs a finite light angle")
    alpha = alpha.convert("L")
    if contact_y is not None and (type(contact_y) is not int or not 0 <= contact_y < alpha.height):
        raise ValueError("floor shadow contact_y must be a row within the input")
    layer = Image.new("RGBA", alpha.size)
    # Ignore very faint fringe pixels when estimating where the feet touch.
    bbox = alpha.point(lambda a: 255 if a >= 32 else 0).getbbox()
    if bbox is None or length == 0 or opacity == 0:
        return layer
    row = bbox[3] - 1 if contact_y is None else contact_y
    if row < bbox[1]:
        return layer
    if row < alpha.height - 1:
        alpha.paste(0, (0, row + 1, alpha.width, alpha.height))
    # Pillow evaluates the transform at pixel centers.
    base = row + .5
    height = max(1, row - bbox[1])
    theta = math.radians(light_angle % 360)
    dx = -height * length * math.cos(theta)
    dy = -height * length * .55 * math.sin(theta)

    def at(vertical):
        return alpha.transform(
            alpha.size, Image.Transform.AFFINE,
            (1, -dx / vertical, base * dx / vertical,
             0, -height / vertical, base + base * height / vertical),
            resample=Image.Resampling.BILINEAR)

    # A sideways light collapses the vertical axis. Keep a subpixel-width
    # raster approximation that passes continuously through the horizontal.
    if abs(dy) < 1.5:
        projected = Image.blend(at(-1.5), at(1.5), (dy + 1.5) / 3)
    else:
        projected = at(dy)
    if blur:
        projected = projected.filter(ImageFilter.GaussianBlur(blur))
    matte = np.rint(np.asarray(projected, dtype=np.float32) * opacity).astype(np.uint8)
    layer.putalpha(Image.fromarray(matte))
    return layer
