"""Generate a synthetic comparison from scratch after installing the package."""
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from silhouette_light import Settings, render


def star(x, y, r, inner, count):
    return [(x + cos(i*pi/count) * (inner if i%2 else r),
             y + sin(i*pi/count) * (inner if i%2 else r))
            for i in range(2*count)]


def main():
    root = Path(__file__).parent
    root = root / "output"
    root.mkdir(exist_ok=True)
    shape = Image.new("RGBA", (400, 360))
    ink = ImageDraw.Draw(shape)
    ink.polygon(star(202, 180, 134, 86, 8), "#182039")
    ink.polygon(star(202, 180, 122, 79, 8), "#ff674b")
    ink.ellipse((136, 114, 268, 246), "#ffb04a", "#182039", 6)
    ink.polygon(star(202, 180, 56, 18, 4), "#182039")
    ink.ellipse((194, 172, 210, 188), "#fff4cf")
    for x, y, r in [(78, 68, 22), (320, 260, 16), (337, 72, 10)]:
        ink.polygon(star(x, y, r, r/3, 4), "#ffefbc")
    grid = Image.new("RGBA", shape.size, "#447883")
    draw = ImageDraw.Draw(grid)
    for x in range(0, 400, 20):
        draw.line((x, 0, x, 360), "#538995")
    for y in range(0, 360, 20):
        draw.line((0, y, 400, y), "#538995")
    panels = Image.new("RGB", (1216, 420), "#161f32")
    font = ImageFont.load_default(size=21)
    for i, (title, angle) in enumerate([("01   Original", None),
                                        ("02   Light  -30°", -30),
                                        ("03   Light  150°", 150)]):
        frame = (Image.alpha_composite(grid, shape) if angle is None else
                 render(shape, grid, Settings(light_angle=angle))["composite"])
        x = 4 + i*404
        panels.paste(frame, (x, 4))
        ImageDraw.Draw(panels).text((x+20, 380), title, "#fff6df", font=font)
    for name, image in [("shape", shape), ("grid", grid),
                        ("comparison", panels.quantize(96))]:
        with (root / f"{name}.png").open("xb") as stream:
            image.save(stream, "PNG")


if __name__ == "__main__":
    main()
