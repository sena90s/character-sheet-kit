import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
from PIL import Image, ImageDraw

from silhouette_light import Settings
from silhouette_light.animation import animate
from silhouette_light.cli import main
from silhouette_light.floor import project_floor_shadow


def figure(dx=0):
    image = Image.new("RGBA", (180, 140))
    draw = ImageDraw.Draw(image)
    draw.rectangle((71 + dx, 30, 107 + dx, 79), fill="#447788")
    draw.rectangle((73 + dx, 70, 83 + dx, 99), fill="#ff9060")
    draw.rectangle((97 + dx, 70, 107 + dx, 99), fill="#ff9060")
    return image


class FloorProjectionTests(TestCase):
    def test_opposite_directions_keep_the_same_foot_row(self):
        alpha = figure().getchannel("A")
        source = alpha.tobytes()
        left = project_floor_shadow(alpha, -35, length=.7, blur=0).getchannel("A")
        right = project_floor_shadow(alpha, -145, length=.7, blur=0).getchannel("A")
        self.assertLess(left.getbbox()[0], 58)
        self.assertGreater(right.getbbox()[2], 124)
        for shadow in (left, right):
            self.assertGreater(shadow.getpixel((77, 99)), 40)
            self.assertGreater(shadow.getpixel((103, 99)), 40)
            self.assertEqual(shadow.getpixel((90, 99)), 0)
        self.assertEqual(source, alpha.tobytes())

    def test_length_changes_reach_not_contact_or_direction(self):
        alpha = figure().getchannel("A")
        extents = []
        for length in (.35, .85):
            layer = project_floor_shadow(alpha, -145, length=length, blur=0)
            self.assertGreater(layer.getpixel((77, 99))[3], 40)
            extents.append(layer.getbbox()[2])
        self.assertGreater(extents[1] - extents[0], 20)
        self.assertIsNone(project_floor_shadow(alpha, -145, length=0).getbbox())

    def test_blur_softens_edges_without_exceeding_opacity(self):
        alpha = figure().getchannel("A")
        hard = project_floor_shadow(alpha, -145, blur=0, opacity=.5)
        soft = project_floor_shadow(alpha, -145, blur=3, opacity=.5)
        self.assertNotEqual(hard.tobytes(), soft.tobytes())
        self.assertLessEqual(soft.getchannel("A").getextrema()[1], 128)

    def test_horizontal_angle_is_continuous_and_empty_input_stays_empty(self):
        alpha = figure().getchannel("A")
        left, middle, right = [np.asarray(project_floor_shadow(alpha, a, blur=1))
                               for a in (-.03, 0, .03)]
        self.assertTrue(middle[..., 3].any())
        self.assertLess(np.abs(left.astype(float) - right).mean(), 1.0)
        self.assertIsNone(project_floor_shadow(Image.new("L", alpha.size), 0).getbbox())

    def test_cli_renders_fixed_light_with_keyed_floor_length(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            src, spec, out = p / "source.png", p / "light.json", p / "frames"
            original = figure()
            original.save(src)
            raw = src.read_bytes()
            spec.write_text(json.dumps({
                "keyframes": [{"frame": 0, "angle": -145}],
                "floor_shadow": {"contact_y": 99, "blur": 0,
                                 "length_keyframes": [{"frame": 0, "length": 0},
                                                      {"frame": 2, "length": .8}]},
            }), encoding="utf-8")
            cmd = ["animate", str(src), "--timeline", str(spec), "--frames", "3",
                   "--out-dir", str(out)]
            self.assertEqual(main(cmd), 0)
            frames = [Image.open(out / f"{n:05d}.png") for n in range(3)]
            try:
                extents = [im.getbbox()[2] for im in frames]
                self.assertEqual(extents, sorted(set(extents)))
                for im in frames:
                    self.assertEqual(im.getpixel((89, 46)), original.getpixel((89, 46)))
                    self.assertEqual(im.getpixel((0, 0))[3], 0)
            finally:
                for im in frames:
                    im.close()
            self.assertEqual(main(cmd), 2)
            self.assertEqual(src.read_bytes(), raw)

    def test_sequence_uses_each_frames_new_foot_position(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            inputs = p / "input"
            inputs.mkdir()
            figure().save(inputs / "a.png")
            figure(15).save(inputs / "b.png")
            spec = p / "light.json"
            spec.write_text('{"keyframes":[{"frame":0,"angle":-145}],'
                            '"floor_shadow":{"length":0.4,"blur":0}}', encoding="utf-8")
            settings = Settings(outline_enabled=False, bright_enabled=False, dark_enabled=False)
            animate(inputs, spec, p / "out", settings=settings)
            with Image.open(p / "out/00000.png") as a, Image.open(p / "out/00001.png") as b:
                self.assertEqual(b.getbbox()[2] - a.getbbox()[2], 15)
                self.assertEqual(a.getpixel((77, 99))[3], 255)
                self.assertEqual(b.getpixel((92, 99))[3], 255)

    def test_invalid_settings_do_not_create_output(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            src, spec, out = p / "source.png", p / "light.json", p / "frames"
            figure().save(src)
            for bad in (None, {"opacity": 2}, {"length": -1}, {"blur": True},
                        {"contact_y": 999}, {"length_keyframes": []},
                        {"length": .5, "length_keyframes": [{"frame": 0, "length": .5}]},
                        {"length_keyframes": [{"frame": 4, "length": .3}]}):
                with self.subTest(floor=bad), self.assertRaises(ValueError):
                    spec.write_text(json.dumps({"keyframes": [{"frame": 0, "angle": 0}],
                                                "floor_shadow": bad}), encoding="utf-8")
                    animate(src, spec, out, frame_count=3)
                self.assertFalse(out.exists())

    def test_custom_floor_replaces_legacy_shadow_not_hides_art(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            src, spec = p / "source.png", p / "light.json"
            figure().save(src)
            spec.write_text('{"keyframes":[{"frame":0,"angle":-145}],'
                            '"floor_shadow":{"length":0.5}}', encoding="utf-8")
            animate(src, spec, p / "a", frame_count=1, settings=Settings(shadow_enabled=True))
            animate(src, spec, p / "b", frame_count=1, settings=Settings(shadow_enabled=False))
            self.assertEqual((p / "a/00000.png").read_bytes(), (p / "b/00000.png").read_bytes())
