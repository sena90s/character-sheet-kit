"""Make a synthetic subject and a timeline for the flat-floor projection."""
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "examples/floor-input")
    out.mkdir(parents=True, exist_ok=False)
    image = Image.new("RGBA", (480, 330))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((203, 129, 228, 237), radius=9, fill="#404a69")
    draw.rounded_rectangle((246, 129, 269, 237), radius=9, fill="#404a69")
    draw.ellipse((196, 223, 229, 244), fill="#51392e")
    draw.ellipse((245, 223, 277, 244), fill="#51392e")
    draw.rounded_rectangle((191, 103, 279, 175), radius=22, fill="#508781")
    draw.rounded_rectangle((178, 117, 205, 176), radius=12, fill="#508781")
    draw.rounded_rectangle((263, 116, 291, 153), radius=12, fill="#508781")
    draw.ellipse((204, 45, 267, 111), fill="#ffd397")
    draw.pieslice((203, 43, 267, 103), 175, 359, fill="#553d44")
    image.save(out / "character.png")
    preset = {"outline_enabled": False, "bright_enabled": False, "dark_enabled": False}
    (out / "floor-only.json").write_text(json.dumps(preset) + "\n", encoding="utf-8")
    timeline = {
        "keyframes": [{"frame": 0, "angle": -145}, {"frame": 20, "angle": -35},
                      {"frame": 47, "angle": -35}],
        "floor_shadow": {
            "length_keyframes": [{"frame": 0, "length": .30},
                                 {"frame": 20, "length": .30},
                                 {"frame": 47, "length": .80}],
            "opacity": .36, "blur": 2,
        },
    }
    (out / "floor.json").write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
