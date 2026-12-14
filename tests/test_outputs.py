from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image, ImageDraw
from silhouette_light.cli import main


class OutputSafety(TestCase):
    def test_collisions_leave_inputs_and_outputs_untouched(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "character.png"
            out = Path(tmp) / "out.png"
            Image.new("RGBA", (64, 64), "red").save(src)
            original = src.read_bytes()
            for target, flags in [(src, []), (out, ["--save-preset", str(src)]),
                                  (out, ["--layers-dir", tmp]),
                                  (out, ["--save-preset", str(out)])]:
                with self.subTest(target=target, flags=flags):
                    rc = main(["apply", str(src), "--out", str(target), *flags])
                    self.assertEqual(rc, 2)
                    self.assertEqual(src.read_bytes(), original)
                    self.assertFalse(out.exists())


    def test_webp_input_with_dark_band_to_jpeg(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "character.webp"
            figure = Image.new("RGBA", (100, 80))
            ImageDraw.Draw(figure).rectangle((40, 20, 59, 59), fill="red")
            figure.save(src, lossless=True)
            original = src.read_bytes()
            for extension in ("jpg", "JPEG"):
                with self.subTest(extension=extension):
                    out = root / f"out.{extension}"
                    folder = root / f"layers-{extension}"
                    self.assertEqual(main([
                        "apply", str(src), "--out", str(out),
                        "--layers-dir", str(folder), "--dark-xy=-16,0",
                        "--dark-opacity", "0.5", "--no-bright", "--no-outline",
                    ]), 0)
                    with Image.open(out) as result:
                        self.assertEqual(result.format, "JPEG")
                        self.assertEqual(result.mode, "RGB")
                        self.assertEqual(result.size, figure.size)
                        for channel in result.getpixel((29, 40)):
                            self.assertAlmostEqual(channel, 128, delta=6)
                        for channel in result.getpixel((10, 10)):
                            self.assertGreaterEqual(channel, 250)
                    with Image.open(folder / "transparent.png") as layer:
                        self.assertEqual(layer.format, "PNG")
                        self.assertEqual(layer.getpixel((10, 10))[3], 0)
                    self.assertEqual(src.read_bytes(), original)
