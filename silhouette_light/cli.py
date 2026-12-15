"""Command line interface: silhouette-light apply ..."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image

from . import Settings, __version__, load_preset, render, save_preset


def _xy(text: str) -> tuple[int, int]:
    x, y = text.split(",")
    return int(x), int(y)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="silhouette-light",
                                description="Light-linked bright/dark "
                                            "silhouette bands by compositing")
    p.add_argument("--version", action="version",
                   version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("apply", help="apply decoration to a character image")
    a.add_argument("character", help="character image (transparent PNG/WebP, "
                                     "white or chroma-key background)")
    a.add_argument("--background", help="background image to composite over")
    a.add_argument("--mask", help="explicit character mask image")
    a.add_argument("--auto-mask", action="store_true",
                   help="extract the character mask automatically from a "
                        "composited image (optional rembg dependency); "
                        "without --background the original image is used "
                        "as the background")
    a.add_argument("--auto-mask-model", default="isnet-anime",
                   help="rembg model for --auto-mask (default isnet-anime)")
    a.add_argument("--no-mask-cleanup", action="store_true",
                   help="skip the standard cleanup that removes small "
                        "false-positive blobs from the auto mask")
    a.add_argument("--save-mask",
                   help="also write the mask used (e.g. from --auto-mask) "
                        "to this PNG path for inspection")
    a.add_argument("--key", help="key colour to remove, e.g. white or #00ff00")
    a.add_argument("--preset", help="preset JSON to load")
    a.add_argument("--save-preset", help="write the effective preset JSON here")
    a.add_argument("--out", required=True, help="output image path (.png, .jpg or .jpeg)")
    a.add_argument("--layers-dir", help="also write each layer PNG here")
    a.add_argument("--light-angle", type=float,
                   help="degrees toward the light (-45 = upper right)")
    a.add_argument("--bright-xy", type=_xy, help="bright offset px, e.g. 12,-8")
    a.add_argument("--dark-xy", type=_xy, help="dark offset px, e.g. -18,12")
    a.add_argument("--bright-offset-ratio", type=float)
    a.add_argument("--dark-offset-ratio", type=float)
    a.add_argument("--outline-opacity", type=float)
    a.add_argument("--bright-opacity", type=float)
    a.add_argument("--dark-opacity", type=float)
    a.add_argument("--dark-color",
                   help="dark band colour: #000000 (default), #rrggbb, "
                        "or auto for the character's dominant colour")
    a.add_argument("--outline-blur", type=float)
    a.add_argument("--bright-blur", type=float)
    a.add_argument("--dark-blur", type=float)
    a.add_argument("--overlap", choices=("normal", "dark-on-top",
                                         "bright-only", "dark-only"))
    a.add_argument("--no-outline", action="store_true")
    a.add_argument("--outline-variable", action="store_true",
                   help="curvature-variable outline width: concave "
                        "parts up to +60%%, convex tips down to -40%%")
    a.add_argument("--outline-dark-side", action="store_true",
                   help="strengthen the outline on the dark-band side; "
                        "combine with --outline-variable for both")
    a.add_argument("--no-bright", action="store_true")
    a.add_argument("--no-dark", action="store_true")
    a.add_argument("--shadow", action="store_true",
                   help="enable the soft floor-shadow silhouette")
    m = sub.add_parser("animate", help="render a light timeline to transparent PNG frames")
    m.add_argument("source", help="RGBA still or a directory of sorted PNG frames")
    m.add_argument("--timeline", required=True, help="JSON light keyframes, optional cast masks and floor projection")
    m.add_argument("--out-dir", required=True, help="new directory for transparent PNG frames")
    m.add_argument("--frames", type=int, help="number of frames for a still (default: 48)")
    m.add_argument("--fps", type=int, default=24, help="MP4 frames per second")
    m.add_argument("--preset", help="existing silhouette-light settings JSON")
    m.add_argument("--neutral-base", help="prepared still with identical alpha but weaker baked shadows")
    m.add_argument("--preview", help="optional H.264 MP4 with an opaque matte (FFmpeg required)")
    m.add_argument("--matte", default="#d0d1d9", help="preview background color")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "animate":
        from .animation import animate

        try:
            count = animate(
                args.source, args.timeline, args.out_dir, frame_count=args.frames,
                fps=args.fps, neutral=args.neutral_base, preview=args.preview,
                matte=args.matte, settings=load_preset(args.preset) if args.preset else None)
        except (ValueError, TypeError, OSError, subprocess.CalledProcessError) as exc:
            print(f"Animation failed: {exc}", file=sys.stderr)
            return 2
        print(f"{count} frames: {args.out_dir}")
        return 0
    settings = load_preset(args.preset) if args.preset else Settings()
    for name in ("light_angle", "bright_xy", "dark_xy",
                 "bright_offset_ratio", "dark_offset_ratio",
                 "outline_opacity", "bright_opacity", "dark_opacity",
                 "dark_color",
                 "outline_blur", "bright_blur", "dark_blur", "overlap"):
        value = getattr(args, name)
        if value is not None:
            setattr(settings, name, value)
    settings.outline_enabled = settings.outline_enabled and not args.no_outline
    settings.outline_variable = settings.outline_variable \
        or args.outline_variable
    settings.outline_dark_side = settings.outline_dark_side \
        or args.outline_dark_side
    settings.bright_enabled = settings.bright_enabled and not args.no_bright
    settings.dark_enabled = settings.dark_enabled and not args.no_dark
    settings.shadow_enabled = settings.shadow_enabled or args.shadow

    mask = args.mask
    background = args.background
    if args.auto_mask:
        if args.mask or args.key:
            print("--auto-mask cannot be combined with --mask/--key",
                  file=sys.stderr)
            return 2
        from .segment import AutoMaskUnavailable, auto_mask
        try:
            mask = auto_mask(args.character, model=args.auto_mask_model,
                             clean=not args.no_mask_cleanup)
        except AutoMaskUnavailable as exc:
            print(exc, file=sys.stderr)
            return 2
        if background is None:
            # Decorate in place over the original composited image.
            background = args.character
    layers = render(args.character, background=background,
                    settings=settings, mask=mask, key=args.key)
    out = Path(args.out)
    jpeg = out.suffix.lower() in {".jpg", ".jpeg"}
    jobs = [(out, layers["composite"])]
    if args.layers_dir:
        jobs.extend((Path(args.layers_dir) / f"{name}.png", image)
                    for name, image in layers.items())
    if args.save_mask:
        if mask is None:
            print("--save-mask requires --auto-mask or --mask", file=sys.stderr)
            return 2
        if isinstance(mask, Image.Image):
            saved = mask.convert("L")
        else:
            with Image.open(mask) as source:
                saved = source.convert("L")
        jobs.append((Path(args.save_mask), saved))
    paths = [path for path, _ in jobs]
    if args.save_preset:
        paths.append(Path(args.save_preset))
    if (len({p.resolve() for p in paths}) != len(paths)
            or any(p.exists() or p.is_symlink() for p in paths)):
        print("Choose distinct, unused output paths.", file=sys.stderr)
        return 2
    try:
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
        for path, image in jobs:
            with path.open("xb") as stream:
                if path == out and jpeg:
                    matte = Image.new("RGBA", image.size, "white")
                    matte.alpha_composite(image)
                    matte.convert("RGB").save(
                        stream, format="JPEG", quality=95, subsampling=0)
                else:
                    image.save(stream, format="PNG")
        if args.save_preset:
            save_preset(settings, args.save_preset)
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
