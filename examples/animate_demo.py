"""Create synthetic inputs and an example timeline (no downloads needed)."""
import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "examples/animation-input")
    folder.mkdir(parents=True, exist_ok=False)
    size = (256, 304)
    original = Image.new("RGBA", size)
    art = ImageDraw.Draw(original)
    art.rounded_rectangle((86, 124, 169, 265), radius=19, fill="#7da5b7")
    art.ellipse((73, 44, 182, 167), fill="#ffd194")
    art.polygon([(76, 98), (82, 63), (106, 44), (150, 44), (173, 65),
                 (180, 89), (155, 82), (127, 105), (106, 86)], fill="#57415d")
    for x in (105, 150):
        art.ellipse((x-3, 121, x+3, 127), fill="#37293c")
    caster = Image.new("L", size)
    ImageDraw.Draw(caster).polygon([(76, 98), (86, 66), (170, 66), (180, 89),
                                   (155, 82), (127, 105), (106, 86)], fill=255)
    receiver = Image.new("L", size)
    ImageDraw.Draw(receiver).polygon([(81, 100), (106, 87), (127, 106), (155, 83),
                                     (174, 90), (173, 116), (87, 116)], fill=255)
    for name, image in [("character.png", original), ("hair.png", caster), ("forehead.png", receiver)]:
        image.save(folder / name)
    (folder / "light.json").write_text(json.dumps({
        "keyframes": [{"frame": 0, "angle": -135},
                      {"frame": 24, "angle": -45},
                      {"frame": 47, "angle": 45}],
        "shadows": [{"caster": "hair.png", "receiver": "forehead.png",
                     "distance": 11, "opacity": 0.32, "blur": 1.5}],
    }, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
