"""Auto-mask front stage: plumbing tests that need no rembg install.

The real model run is opt-in (SILHOUETTE_TEST_AUTO_MASK=1) because it
downloads ~170 MB of weights on first use.
"""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

from silhouette_light.cli import main
from silhouette_light.segment import (AutoMaskUnavailable, auto_mask,
                                      clean_mask, is_available)


def fake_rembg(mask_value=200):
    module = types.ModuleType("rembg")
    module.new_session = lambda model: ("session", model)

    def remove(image, session=None, only_mask=False):
        assert only_mask
        return Image.new("L", image.size, mask_value)

    module.remove = remove
    return module


class AutoMask(unittest.TestCase):
    def test_plumbing_with_fake_rembg(self):
        im = Image.new("RGB", (40, 30), (10, 20, 30))
        with mock.patch.dict(sys.modules, {"rembg": fake_rembg()}):
            mask = auto_mask(im)
        self.assertEqual(mask.mode, "L")
        self.assertEqual(mask.size, (40, 30))
        self.assertEqual(mask.getpixel((0, 0)), 200)

    def test_clean_mask_removes_small_false_positive(self):
        mask = Image.new("L", (400, 400), 0)
        d = ImageDraw.Draw(mask)
        d.rectangle((150, 50, 249, 349), fill=255)   # the person
        d.rectangle((10, 100, 17, 115), fill=255)    # background speck
        d.rectangle((300, 50, 379, 349), fill=255)   # second person
        cleaned = clean_mask(mask)
        self.assertEqual(cleaned.getpixel((200, 200)), 255)
        self.assertEqual(cleaned.getpixel((340, 200)), 255)
        self.assertEqual(cleaned.getpixel((13, 107)), 0)

    def test_missing_dependency_is_a_clear_error(self):
        if is_available():
            self.skipTest("rembg installed; missing-dep path not testable")
        with self.assertRaises(AutoMaskUnavailable) as ctx:
            auto_mask(Image.new("RGB", (8, 8)))
        self.assertIn("rembg", str(ctx.exception))

    def test_cli_auto_mask_uses_original_as_background(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, out = root / "in.png", root / "o.png"
            mask_out = root / "mask.png"
            im = Image.new("RGB", (60, 60), (70, 80, 90))
            ImageDraw.Draw(im).rectangle((20, 15, 39, 44),
                                         fill=(200, 30, 30))
            im.save(src)
            # Fake mask: only the rectangle is the character.
            module = types.ModuleType("rembg")
            module.new_session = lambda model: None

            def remove(image, session=None, only_mask=False):
                m = Image.new("L", image.size, 0)
                ImageDraw.Draw(m).rectangle((20, 15, 39, 44), fill=255)
                return m

            module.remove = remove
            with mock.patch.dict(sys.modules, {"rembg": module}):
                rc = main(["apply", str(src), "--auto-mask",
                           "--save-mask", str(mask_out),
                           "--out", str(out)])
            self.assertEqual(rc, 0)
            with Image.open(out) as result:
                self.assertEqual(result.size, (60, 60))
                # Background corner keeps the original colour; the dark
                # band darkens the area left of the character.
                self.assertEqual(result.convert("RGB").getpixel((2, 2)),
                                 (70, 80, 90))
                self.assertLess(
                    result.convert("RGB").getpixel((17, 32))[0], 70)
            with Image.open(mask_out) as saved:
                self.assertEqual(saved.getpixel((30, 30)), 255)
                self.assertEqual(saved.getpixel((2, 2)), 0)

    def test_cli_rejects_auto_mask_with_explicit_mask(self):
        rc = main(["apply", "in.png", "--auto-mask", "--mask", "m.png",
                   "--out", "o.png"])
        self.assertEqual(rc, 2)

    @unittest.skipUnless(os.environ.get("SILHOUETTE_TEST_AUTO_MASK"),
                         "real model run is opt-in (downloads weights)")
    def test_real_model_extracts_something(self):
        # Synthetic anime-like figure (hair, face, eyes, body); a plain
        # ellipse is not recognised as a character by the model.
        im = Image.new("RGB", (400, 400), (240, 240, 240))
        d = ImageDraw.Draw(im)
        d.ellipse((110, 40, 290, 320), fill=(90, 50, 30))
        d.ellipse((140, 90, 260, 260), fill=(255, 220, 190))
        d.ellipse((165, 160, 185, 195), fill=(40, 20, 20))
        d.ellipse((215, 160, 235, 195), fill=(40, 20, 20))
        d.rectangle((150, 300, 250, 400), fill=(200, 40, 60))
        mask = auto_mask(im)
        self.assertEqual(mask.size, im.size)
        self.assertGreater(mask.getextrema()[1], 128)


if __name__ == "__main__":
    unittest.main()
