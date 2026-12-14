"""Optional automatic character-mask extraction for composited images.

The core engine (``silhouette_light``) depends only on Pillow and NumPy.
This module is the optional front stage for images that have neither
transparency nor a mask: it asks rembg's ``isnet-anime`` model (tuned for
anime/illustration characters) for a mask, which is then handed to
:func:`silhouette_light.render` like any explicit ``--mask``.

rembg is *not* a core dependency.  Install it only where auto-masking is
needed::

    pip install "silhouette-light-engine[segment]"   # rembg[cpu]

The model weights (~170 MB) are downloaded by rembg on first use into the
user cache (``~/.rembg/models/``); they are never bundled with this package.
Extraction quality is the model's: fine hair strands, chains, held items
and background regions similar to the character can be missed or included.
Always eyeball the mask (``--save-mask``) before trusting the composite.
"""
from __future__ import annotations

import importlib.util
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

DEFAULT_MODEL = "isnet-anime"

__all__ = ["DEFAULT_MODEL", "AutoMaskUnavailable", "auto_mask",
           "clean_mask", "is_available"]


def clean_mask(mask: Image.Image, threshold: int = 128) -> Image.Image:
    """Remove small false-positive blobs from an extracted mask.

    The model occasionally marks a piece of background (a mountain, a
    sign) as character; shifted into a band, that speck shows up as an
    isolated dark/bright shape away from the person.  Standard cleanup:
    binarise at ``threshold``, label connected components, and drop any
    component that is both tiny relative to the image (<0.1% of pixels)
    and tiny relative to the largest component (<2%).  The largest
    component is always kept, and so are other large ones, so separated
    people in a group shot survive.  Soft alpha inside the kept region
    (dilated by 2 px to preserve the anti-aliased edge) is preserved.
    """
    alpha = np.asarray(mask.convert("L"))
    binary = alpha >= threshold
    if not binary.any():
        return mask.convert("L")
    height, width = binary.shape
    labels = np.zeros(binary.shape, dtype=np.int32)
    areas: list[int] = []
    for sy, sx in zip(*np.nonzero(binary)):
        if labels[sy, sx]:
            continue
        label = len(areas) + 1
        area = 0
        queue = deque([(sy, sx)])
        labels[sy, sx] = label
        while queue:
            y, x = queue.popleft()
            area += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if (0 <= ny < height and 0 <= nx < width
                            and binary[ny, nx] and not labels[ny, nx]):
                        labels[ny, nx] = label
                        queue.append((ny, nx))
        areas.append(area)
    largest = max(areas)
    keep = [label for label, area in enumerate(areas, start=1)
            if not (area < 0.001 * alpha.size and area < 0.02 * largest)]
    if len(keep) == len(areas):
        return mask.convert("L")
    kept = np.isin(labels, keep)
    allowed = np.asarray(
        Image.fromarray((kept * 255).astype(np.uint8))
        .filter(ImageFilter.MaxFilter(5))) > 0
    cleaned = np.where(allowed, alpha, 0).astype(np.uint8)
    return Image.fromarray(cleaned, mode="L")


class AutoMaskUnavailable(RuntimeError):
    """Raised when --auto-mask is requested but rembg is not installed."""


def is_available() -> bool:
    return importlib.util.find_spec("rembg") is not None


def auto_mask(image, model: str = DEFAULT_MODEL,
              clean: bool = True) -> Image.Image:
    """Return an ``L``-mode character mask for a composited image.

    ``image`` is a path or a PIL image.  Raises
    :class:`AutoMaskUnavailable` with install instructions when the
    optional rembg dependency is missing.  ``clean`` applies the
    standard small-blob cleanup (:func:`clean_mask`); pass False to
    get the model's raw mask.
    """
    try:
        from rembg import new_session, remove
    except ImportError as exc:
        raise AutoMaskUnavailable(
            "auto-mask needs the optional rembg dependency; install it "
            "with: pip install \"silhouette-light-engine[segment]\" "
            "(or: pip install \"rembg[cpu]\"). The core engine itself "
            "only needs Pillow and NumPy."
        ) from exc
    im = image if isinstance(image, Image.Image) else Image.open(image)
    im.load()
    rgb = im.convert("RGB")
    session = new_session(model)
    mask = remove(rgb, session=session, only_mask=True)
    mask = mask.convert("L")
    if mask.size != rgb.size:
        mask = mask.resize(rgb.size)
    return clean_mask(mask) if clean else mask
