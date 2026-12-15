"""Render image sequences and mask-based cast shadows, without painting over inputs."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageColor, ImageFilter

from . import Settings, render
from .floor import checked_number, project_floor_shadow


def angles(keyframes, count, ease=True):
    """Interpolate the shortest signed arc; hold before/after the keyed range."""
    if not 1 <= count <= 3600:
        raise ValueError("frame count must be 1..3600")
    if not keyframes:
        raise ValueError("provide at least one light keyframe")
    times = [k[0] for k in keyframes]
    values = [k[1] for k in keyframes]
    if (any(type(t) is not int or not 0 <= t < count for t in times)
            or times != sorted(set(times))
            or any(type(a) not in (int, float) or not math.isfinite(a) for a in values)):
        raise ValueError("light keyframes need increasing frame numbers and finite angles")
    values = [a % 360 for a in values]
    for frame in range(count):
        i = bisect_right(times, frame)
        if i == 0 or i == len(times):
            yield values[0] if i == 0 else values[-1]
            continue
        t = (frame - times[i - 1]) / (times[i] - times[i - 1])
        if ease:
            t = (1 - math.cos(math.pi * t)) / 2
        start, end = values[i - 1:i + 1]
        delta = (end - start + 180) % 360 - 180
        yield (start + t * delta) % 360


@dataclass(frozen=True)
class CastShadow:
    """A translated 'caster' mask clipped to a hand-authored 'receiver' mask."""
    caster: Image.Image
    receiver: Image.Image
    distance: float
    opacity: float = 0.32
    blur: float = 1.5


def shade_character(character, light_angle, shadows):
    """Darken fully opaque pixels only, retaining alpha, edges and the source."""
    character = character.convert("RGBA")
    if not shadows:
        return character
    rgba = np.array(character)
    opaque = rgba[:, :, 3] == 255
    gain = np.ones(opaque.shape, dtype=np.float32)
    rad = math.radians(light_angle % 360)
    for layer in shadows:
        if layer.caster.size != character.size or layer.receiver.size != character.size:
            raise ValueError("caster and receiver masks must match the character size")
        vals = (layer.distance, layer.opacity, layer.blur)
        if (not all(type(v) in (int, float) and math.isfinite(v) for v in vals)
                or not 0 <= layer.opacity <= 1 or not 0 <= layer.blur <= 100
                or not 0 <= layer.distance <= max(character.size)):
            raise ValueError("invalid shadow distance, opacity or blur")
        # Pillow's inverse transform samples back toward the light.
        shifted = layer.caster.convert("L").transform(
            character.size, Image.Transform.AFFINE,
            (1, 0, layer.distance * math.cos(rad),
             0, 1, layer.distance * math.sin(rad)),
            resample=Image.Resampling.BILINEAR)
        if layer.blur:
            shifted = shifted.filter(ImageFilter.GaussianBlur(layer.blur))
        c = np.asarray(shifted, dtype=np.float32) / 255
        r = np.asarray(layer.receiver.convert("L"), dtype=np.float32) / 255
        gain *= 1 - c * r * opaque * layer.opacity
    rgba[:, :, :3] = np.rint(rgba[:, :, :3] * gain[:, :, None]).astype(np.uint8)
    return Image.fromarray(rgba)


def _load(path, mode):
    with Image.open(path) as image:
        if image.is_animated:
            raise ValueError(f"input must be a still image: {path.name}")
        return image.convert(mode)


def _files(path):
    if not path.is_dir():
        return [path]
    return sorted(q for q in path.iterdir() if q.is_file() and q.suffix.lower() == ".png")


def _floor_spec(floor, count, ease):
    keys = {"length", "length_keyframes", "opacity", "blur", "contact_y"}
    if not isinstance(floor, dict) or set(floor) - keys:
        raise ValueError("floor_shadow accepts length, length_keyframes, opacity, blur and contact_y")
    if "length_keyframes" in floor and "length" in floor:
        raise ValueError("use either floor shadow length or length_keyframes")
    options = {name: checked_number(floor.get(name, default), name, limit)
               for name, default, limit in (("opacity", .27, 1), ("blur", 2.0, 50))}
    if "contact_y" in floor:
        row = floor["contact_y"]
        if type(row) is not int or row < 0:
            raise ValueError("floor shadow contact_y must be a nonnegative integer row")
        options["contact_y"] = row
    if "length_keyframes" not in floor:
        lengths = [checked_number(floor.get("length", .45), "length", 3)] * count
        return options, lengths
    frames = floor["length_keyframes"]
    if (not isinstance(frames, list) or not frames
            or any(not isinstance(k, dict) or set(k) != {"frame", "length"} for k in frames)):
        raise ValueError("floor shadow length_keyframes must contain {frame, length} objects")
    times = [k["frame"] for k in frames]
    if (any(type(t) is not int or not 0 <= t < count for t in times)
            or times != sorted(set(times))):
        raise ValueError("floor shadow keyframes need increasing frame numbers within the timeline")
    values = [checked_number(k["length"], "length", 3) for k in frames]
    lengths = []
    for frame in range(count):
        i = bisect_right(times, frame)
        if i == 0 or i == len(times):
            lengths.append(values[0 if i == 0 else -1])
        else:
            u = (frame - times[i - 1]) / (times[i] - times[i - 1])
            if ease:
                u = (1 - math.cos(math.pi * u)) / 2
            lengths.append(values[i - 1] + u * (values[i] - values[i - 1]))
    return options, lengths


def _spec(path, count):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) - {"keyframes", "shadows", "easing", "floor_shadow"}:
        raise ValueError("timeline accepts keyframes, shadows, easing and floor_shadow")
    easing = data.get("easing", "smooth")
    if easing not in ("smooth", "linear"):
        raise ValueError("easing must be smooth or linear")
    keys = data.get("keyframes")
    if (not isinstance(keys, list)
            or any(not isinstance(k, dict) or k.keys() != {"frame", "angle"} for k in keys)):
        raise ValueError("keyframes must be a list of {frame, angle} objects")
    a = list(angles([(k["frame"], k["angle"]) for k in keys], count, easing == "smooth"))
    shadows = data.get("shadows", [])
    if not isinstance(shadows, list) or len(shadows) > 16:
        raise ValueError("provide a list of at most 16 shadow layers")
    for s in shadows:
        if (not isinstance(s, dict) or not {"caster", "receiver", "distance"} <= s.keys()
                or set(s) - {"caster", "receiver", "distance", "opacity", "blur"}
                or not all(isinstance(s[k], str) and s[k] for k in ("caster", "receiver"))):
            raise ValueError("each shadow needs caster, receiver and distance")
    floor = _floor_spec(data["floor_shadow"], count, easing == "smooth") \
        if "floor_shadow" in data else None
    return a, shadows, floor


def animate(source, timeline, frames_dir, *, frame_count=None, fps=24,
            neutral=None, preview=None, matte="#d0d1d9", settings=None):
    source, timeline, frames_dir = map(Path, (source, timeline, frames_dir))
    inputs = _files(source)
    if source.is_dir() and frame_count is not None and frame_count != len(inputs):
        raise ValueError("--frames does not match the number of input PNGs")
    count = (frame_count if frame_count is not None else 48) if not source.is_dir() else len(inputs)
    a, shadows, floor = _spec(timeline, count)
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("fps must be 1..120")
    settings = settings or Settings()
    settings.validate()
    if settings.bright_xy is not None or settings.dark_xy is not None:
        raise ValueError("animation presets cannot fix the bright/dark offsets")
    if len(inputs) > 1 and (shadows or neutral is not None):
        raise ValueError("internal masks and neutral base currently require a still character")
    first = _load(inputs[0], "RGBA")
    if floor is not None:
        if floor[0].get("contact_y", 0) >= first.height:
            raise ValueError("floor shadow contact_y must be a row within the input")
        # Do not double up with the older offset-silhouette effect.
        settings = replace(settings, shadow_enabled=False)
    for path in inputs[1:]:
        with Image.open(path) as frame:
            if frame.size != first.size:
                raise ValueError("all input frames must have the same size")
    if neutral is not None:
        plate = _load(Path(neutral), "RGBA")
        if plate.size != first.size or plate.getchannel("A").tobytes() != first.getchannel("A").tobytes():
            raise ValueError("neutral base must match the original size and alpha")
        first = plate
    layers = [
        CastShadow(
            _load(timeline.parent / s["caster"], "L"),
            _load(timeline.parent / s["receiver"], "L"),
            s["distance"], s.get("opacity", 0.32), s.get("blur", 1.5))
        for s in shadows]
    shaded = shade_character(first, a[0], layers)  # validate first, before creating output
    if frames_dir.exists() or frames_dir.is_symlink():
        raise ValueError("choose a new frames directory")
    if preview is not None:
        preview = Path(preview)
        if preview.suffix.lower() != ".mp4" or preview.exists() or preview.is_symlink():
            raise ValueError("choose an unused .mp4 preview path")
        if not shutil.which("ffmpeg"):
            raise ValueError("MP4 preview needs FFmpeg on PATH; omit --preview for PNG only")
        matte = ImageColor.getrgb(matte)
        if len(matte) != 3:
            raise ValueError("preview matte must be opaque")
    frames_dir.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i, angle in enumerate(a):
            frame = first if i == 0 or len(inputs) == 1 else _load(inputs[i], "RGBA")
            body = shaded if i == 0 else shade_character(frame, angle, layers)
            rendered = render(body, settings=replace(settings, light_angle=angle))
            rgba = rendered["transparent"]
            if floor is not None:
                options, lengths = floor
                projected = project_floor_shadow(frame.getchannel("A"), angle,
                                                 length=lengths[i], **options)
                projected.alpha_composite(rgba)
                rgba = projected
            name = f"{i:05d}.png"
            with (frames_dir / name).open("xb") as f:
                rgba.save(f, "PNG")
            if preview is not None:
                canvas = Image.new("RGBA", (rgba.width + rgba.width % 2,
                                            rgba.height + rgba.height % 2), matte)
                canvas.alpha_composite(rgba)
                canvas.convert("RGB").save(tmp / name)
        if preview is not None:
            result = tmp / "preview.mp4"
            subprocess.run(
                ["ffmpeg", "-nostdin", "-loglevel", "error", "-framerate", str(fps),
                 "-i", str(tmp / "%05d.png"), "-an", "-c:v", "libx264",
                 "-profile:v", "baseline", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", str(result)],
                check=True, capture_output=True)
            preview.parent.mkdir(parents=True, exist_ok=True)
            with preview.open("xb") as f, result.open("rb") as g:
                shutil.copyfileobj(g, f)
    return count
