from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image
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
