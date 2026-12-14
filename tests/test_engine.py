import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from silhouette_light import (Settings, dominant_color, load_preset,
                              render, save_preset)
from silhouette_light.cli import main


def character(size=(100, 100)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((40, 30, 59, 69), fill=(200, 30, 30, 255))
    d.ellipse((42, 12, 57, 29), fill=(240, 200, 170, 255))
    return im


class Engine(unittest.TestCase):
    def setUp(self):
        self.c = character()

    def run_image(self, **kw):
        return render(self.c, settings=Settings(**kw))

    def test_outline_and_direction(self):
        # Light from upper right: bright band right/up, dark band left/down.
        layers = self.run_image(light_angle=-45, bright_xy=(10, -10),
                                dark_xy=(-10, 10))
        self.assertGreater(layers["bright"].getpixel((65, 25))[3], 0)
        self.assertGreater(layers["dark"].getpixel((35, 75))[3], 0)
        self.assertEqual(layers["bright"].getpixel((35, 75))[3], 0)
        # Outline hugs the silhouette, outside the body only.
        self.assertGreater(layers["outline"].getpixel((39, 50))[3], 0)
        self.assertEqual(layers["outline"].getpixel((50, 50))[3], 0)

    def test_angle_moves_both_bands(self):
        right = self.run_image(light_angle=0, bright_offset_ratio=0.1,
                               dark_offset_ratio=0.1)
        self.assertGreater(right["bright"].getpixel((65, 50))[3], 0)
        self.assertGreater(right["dark"].getpixel((35, 50))[3], 0)
        left = self.run_image(light_angle=180, bright_offset_ratio=0.1,
                              dark_offset_ratio=0.1)
        self.assertGreater(left["bright"].getpixel((35, 50))[3], 0)
        self.assertGreater(left["dark"].getpixel((65, 50))[3], 0)

    def test_texture_shows_through(self):
        bg = Image.new("RGB", self.c.size, (50, 50, 50))
        ImageDraw.Draw(bg).line((0, 51, 99, 51), (150, 150, 150))
        out = render(self.c, bg, settings=Settings(
            light_angle=0, bright_xy=(10, 0), dark_xy=(-10, 0),
            outline_enabled=False))["composite"]
        # Dark band over the bright line stays brighter than over plain bg.
        self.assertGreater(out.getpixel((35, 51))[0],
                           out.getpixel((35, 45))[0])
        self.assertLess(out.getpixel((35, 51))[0], 150)

    def test_body_pixels_unchanged(self):
        original = self.c.tobytes()
        layers = self.run_image(outline_blur=3, dark_blur=4)
        self.assertEqual(self.c.tobytes(), original)
        import numpy as np
        before = np.asarray(self.c)
        after = np.asarray(layers["composite"])
        opaque = before[:, :, 3] == 255
        self.assertTrue((before[opaque] == after[opaque]).all())

    def test_mask_wins(self):
        mask = self.c.getchannel("A")
        body = render(self.c.convert("RGB"), mask=mask,
                      key="white")["character"]
        self.assertEqual(body.tobytes(), self.c.tobytes())

    def test_key_colours(self):
        for colour in ("white", "#00ff00"):
            im = Image.new("RGB", (30, 30), colour)
            im.putpixel((10, 10), (10, 20, 30))
            body = render(im, key=colour)["character"]
            self.assertEqual(body.getpixel((10, 10)), (10, 20, 30, 255))
            self.assertEqual(body.getpixel((0, 0))[3], 0)

    def test_overlap_modes(self):
        base = dict(bright_xy=(10, 0), dark_xy=(10, 0),
                    outline_enabled=False)
        normal = self.run_image(**base)["transparent"].getpixel((64, 50))
        dark_top = self.run_image(overlap="dark-on-top",
                                  **base)["transparent"].getpixel((64, 50))
        bright_only = self.run_image(overlap="bright-only",
                                     **base)["transparent"].getpixel((64, 50))
        self.assertLess(dark_top[0], normal[0])
        self.assertGreater(bright_only[0], normal[0])

    def test_large_and_preset_roundtrip(self):
        im = Image.new("RGBA", (4096, 2160), (0, 0, 0, 0))
        ImageDraw.Draw(im).rectangle((1000, 200, 3000, 2000),
                                     fill=(10, 20, 30, 255))
        layers = render(im)
        expected = 1000 - round(4096 * Settings().outline_width_ratio)
        self.assertEqual(layers["outline"].getbbox()[0], expected)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preset.json"
            save_preset(Settings(light_angle=30, dark_xy=(-5, 5)), path)
            loaded = load_preset(path)
            self.assertEqual(loaded.light_angle, 30)
            self.assertEqual(loaded.dark_xy, (-5, 5))

    def test_dark_color_auto_uses_dominant_colour(self):
        # The red body is the largest area of the synthetic character.
        colour = dominant_color(self.c)
        self.assertGreater(colour[0], 150)
        self.assertLess(colour[1], 80)
        layers = self.run_image(dark_color="auto", dark_xy=(-10, 10))
        pixel = layers["dark"].getpixel((35, 50))
        self.assertGreater(pixel[3], 0)
        self.assertGreater(pixel[0], 150)
        fixed = self.run_image(dark_color="#102030", dark_xy=(-10, 10))
        self.assertEqual(fixed["dark"].getpixel((35, 50))[:3],
                         (16, 32, 48))
        with self.assertRaises(ValueError):
            self.run_image(dark_color="not-a-colour")

    def test_outline_variable_curvature(self):
        # L-shaped character: the inner corner is concave, the outer
        # corner convex.  Variable width reaches further into the bay
        # than past the tip, at the same nominal width.
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((40, 40, 159, 99), fill=(200, 30, 30, 255))
        d.rectangle((40, 40, 99, 159), fill=(200, 30, 30, 255))
        kw = dict(outline_width_ratio=0.05, outline_opacity=1.0,
                  bright_enabled=False, dark_enabled=False)
        var = render(im, settings=Settings(outline_variable=True,
                                           **kw))["outline"]
        uni = render(im, settings=Settings(**kw))["outline"]
        # 8 px diagonally into the concave bay (100,100) vs 8 px past
        # the convex outer corner (160,40).
        self.assertGreater(var.getpixel((106, 106))[3],
                           var.getpixel((166, 34))[3])
        self.assertNotEqual(list(var.getdata()), list(uni.getdata()))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, bg, out = root / "in.webp", root / "bg.png", root / "o.png"
            self.c.save(src, lossless=True)
            Image.new("RGB", self.c.size, (80, 90, 100)).save(bg)
            rc = main(["apply", str(src), "--background", str(bg),
                       "--light-angle", "-45", "--out", str(out),
                       "--layers-dir", str(root / "layers")])
            self.assertEqual(rc, 0)
            with Image.open(out) as im:
                self.assertEqual(im.size, self.c.size)
            self.assertTrue((root / "layers" / "dark.png").exists())


if __name__ == "__main__":
    unittest.main()
