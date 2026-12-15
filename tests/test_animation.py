import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
from PIL import Image, ImageDraw
from silhouette_light import Settings
from silhouette_light.animation import CastShadow, angles, animate, shade_character
from silhouette_light.cli import main


class AnimationTests(TestCase):
    def test_timeline_uses_short_arc_and_holds_endpoints(self):
        self.assertEqual(list(angles([(1, 350), (3, 10)], 5)), [350, 350, 0, 10, 10])
        for bad in [[(0, 0), (0, 1)], [(2, 0), (1, 0)], [(0, float("nan"))], [(5, 45)]]:
            with self.subTest(timeline=bad), self.assertRaises(ValueError):
                list(angles(bad, 5))

    def test_shadow_moves_away_from_light_and_preserves_alpha(self):
        figure = Image.new("RGBA", (80, 60))
        ImageDraw.Draw(figure).rectangle((20, 20, 59, 39), fill=(200, 150, 100, 255))
        figure.putpixel((23, 30), (200, 150, 100, 200))
        caster = Image.new("L", figure.size)
        ImageDraw.Draw(caster).rectangle((35, 25, 44, 35), fill=255)
        receiver = Image.new("L", figure.size)
        ImageDraw.Draw(receiver).rectangle((18, 24, 58, 36), fill=255)
        receiver.putpixel((25, 30), 0)
        layer = CastShadow(caster, receiver, distance=12, opacity=.5, blur=0)
        left = shade_character(figure, 0, [layer])
        right = shade_character(figure, 180, [layer])
        for target in (left, right):
            self.assertEqual(figure.getchannel("A").tobytes(), target.getchannel("A").tobytes())
            self.assertEqual(target.getpixel((25, 30)), figure.getpixel((25, 30)))
            self.assertEqual(target.getpixel((23, 30)), figure.getpixel((23, 30)))
            self.assertEqual(target.getpixel((40, 37)), figure.getpixel((40, 37)))
        self.assertEqual(left.getpixel((27, 30)), (100, 75, 50, 255))
        self.assertEqual(right.getpixel((50, 30)), (100, 75, 50, 255))
        self.assertEqual(right.getpixel((27, 30)), figure.getpixel((27, 30)))

    def test_cli_transparent_frames_follow_timeline_and_protect_outputs(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            f, timeline, out = p / "source.png", p / "light.json", p / "frames"
            src = Image.new("RGBA", (100, 80))
            ImageDraw.Draw(src).rectangle((30, 20, 69, 59), fill="red")
            src.save(f)
            original = f.read_bytes()
            timeline.write_text(json.dumps({"keyframes":[{"frame":0,"angle":0},
                                                          {"frame":2,"angle":180}]}))
            cmd = ["animate", str(f), "--timeline", str(timeline), "--frames", "3",
                   "--out-dir", str(out)]
            self.assertEqual(main(cmd), 0)
            self.assertEqual(len(list(out.glob("*.png"))), 3)
            with Image.open(out / "00000.png") as first, Image.open(out / "00002.png") as last:
                self.assertGreater(first.getpixel((26, 38))[3], 0)
                self.assertEqual(last.getpixel((26, 38))[3], 0)
                self.assertGreater(last.getpixel((73, 38))[3], 0)
                self.assertEqual(first.getpixel((0, 0))[3], 0)
            self.assertEqual(main(cmd), 2)
            self.assertEqual(f.read_bytes(), original)
            self.assertEqual(len(list(out.glob("*.png"))), 3)

    def test_neutral_alpha_must_match_and_static_mask_cannot_be_used_on_sequence(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            frames = p / "source"
            frames.mkdir()
            a = Image.new("RGBA", (32, 32))
            ImageDraw.Draw(a).rectangle((8, 8, 20, 20), fill="orange")
            a.save(frames / "000.png")
            a.save(frames / "001.png")
            other = p / "bad.png"
            Image.new("RGBA", a.size, "red").save(other)
            timeline = p / "light.json"
            timeline.write_text('{"keyframes":[{"frame":0,"angle":0}]}')
            out = p / "out"
            with self.assertRaisesRegex(ValueError, "size and alpha"):
                animate(frames / "000.png", timeline, out, neutral=other)
            with self.assertRaisesRegex(ValueError, "still"):
                animate(frames, timeline, out, neutral=other)
            self.assertFalse(out.exists())
            animate(frames, timeline, out, settings=Settings())
            with Image.open(out / "00001.png") as last:
                self.assertTrue(np.any(np.asarray(last)[:, :, 3] == 0))
