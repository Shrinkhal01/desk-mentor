"""Makes every logo file from one picture: assets/logo-source.png.

Run it again only when the logo changes:   .venv/bin/python tools/make_logo.py

The picture holds two eyes, an open one and a closed one. We cut them out, and we cut the open
eye into parts. The app puts the parts together again, so the eye can move and blink.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ASSETS = Path(__file__).resolve().parent.parent / "assets"
PARTS = ASSETS / "logo-parts"

# Places in the source picture: left, top, right, bottom.
OPEN = (92, 126, 874, 754)
CLOSED = (990, 170, 1716, 742)
OPEN_EYE = (102, 263, 806, 694)      # only the eye, without the rays and the waves
CLOSED_EYE = (1000, 293, 1662, 684)
PUPIL = (293, 316, 623, 640)
RAYS = (320, 126, 592, 259)
WAVES = {"wave1": (730, 645), "wave2": (795, 644), "wave3": (850, 644)}  # a point inside each

LIGHT_VIOLET = (160, 128, 255)  # the dark violet of the picture is hard to see on a dark bar
TILE = (244, 240, 255)
NEW_WIDTH = 480                 # the parts are shown at about 40 points, so this is enough


def clean(picture):
    """Remove the almost invisible dirt that image tools leave behind."""
    pixels = np.array(picture.convert("RGBA"))
    pixels[pixels[..., 3] < 24] = 0
    return Image.fromarray(pixels)


def only(picture, box):
    """Keep one part of the picture and make everything else transparent."""
    result = Image.new("RGBA", picture.size)
    result.paste(picture.crop(box), box[:2])
    return result


def piece_at(picture, point):
    """Return the whole piece that this point belongs to, as a black and white mask."""
    solid = picture.getchannel("A").point(lambda strength: 255 if strength else 0)
    ImageDraw.floodfill(solid, point, 128)
    return solid.point(lambda value: 255 if value == 128 else 0)


def without(picture, masks):
    result = picture.copy()
    for mask in masks:
        result.paste((0, 0, 0, 0), (0, 0), mask)
    return result


def paint(picture, color):
    """The same shape in one colour."""
    result = Image.new("RGBA", picture.size, color + (0,))
    result.putalpha(picture.getchannel("A"))
    return result


def round_mask(size, box):
    big = Image.new("L", (size[0] * 2, size[1] * 2))  # twice as big, for a smooth edge
    ImageDraw.Draw(big).ellipse([side * 2 for side in box], fill=255)
    return big.resize(size)


def cut_pupil(eye):
    """Return the pupil, and the eye with white where the pupil was."""
    pupil = eye.copy()
    pupil.putalpha(Image.fromarray(np.minimum(
        np.array(eye.getchannel("A")), np.array(round_mask(eye.size, PUPIL)))))

    left, top, right, bottom = PUPIL
    pixels = np.array(eye).astype(float)
    for y in range(top - 2, bottom + 2):
        # Fill each line with a soft change from the colour on the left to the one on the right.
        half = np.sqrt(max(0, 1 - ((y - (top + bottom) / 2) / ((bottom - top) / 2 + 3)) ** 2))
        middle, reach = (left + right) / 2, half * (right - left) / 2 + 5
        start, end = int(middle - reach), int(middle + reach)
        mix = np.linspace(0, 1, end - start)[:, None]
        pixels[y, start:end] = pixels[y, start - 1] * (1 - mix) + pixels[y, end] * mix
    filled = Image.fromarray(pixels.astype(np.uint8))
    soft = Image.composite(filled.filter(ImageFilter.GaussianBlur(5)), filled,
                           round_mask(eye.size, (left - 2, top + 8, right + 2, bottom - 8)))
    return pupil, soft


def fit_closed_eye(source):
    """Make the closed eye as big as the open one, at the same place, so it can blink."""
    scale = (OPEN_EYE[2] - OPEN_EYE[0]) / (CLOSED_EYE[2] - CLOSED_EYE[0])
    piece = source.crop(CLOSED)
    piece = piece.resize((round(piece.width * scale), round(piece.height * scale)), Image.LANCZOS)
    middle = lambda box: ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)  # noqa: E731
    x = middle(OPEN_EYE)[0] - (middle(CLOSED_EYE)[0] - CLOSED[0]) * scale
    y = middle(OPEN_EYE)[1] - (middle(CLOSED_EYE)[1] - CLOSED[1]) * scale
    result = Image.new("RGBA", source.size)
    result.paste(piece, (round(x), round(y)))
    return result


def on_square(picture, size, part):
    """Put the picture in the middle of a transparent square."""
    picture = picture.crop(picture.getbbox())
    scale = size * part / max(picture.size)
    picture = picture.resize((round(picture.width * scale), round(picture.height * scale)),
                             Image.LANCZOS)
    square = Image.new("RGBA", (size, size))
    square.alpha_composite(picture, ((size - picture.width) // 2, (size - picture.height) // 2))
    return square


def make_app_icon(open_eye):
    """The icon for Spotlight and the Dock: the logo on a light tile."""
    size, edge = 1024, 100
    mask = Image.new("L", (size * 2, size * 2))
    ImageDraw.Draw(mask).rounded_rectangle([edge * 2] * 2 + [(size - edge) * 2] * 2, 370, fill=255)
    icon = Image.new("RGBA", (size, size), TILE + (0,))
    icon.putalpha(mask.resize((size, size)))
    icon.alpha_composite(on_square(open_eye, size, 0.64))
    return icon


def make_menu_icon(eye_and_rays):
    """One colour for the Mac's menu bar. The dark parts stay and the white parts go."""
    pixels = np.array(eye_and_rays).astype(float)
    brightness = pixels[..., :3].mean(axis=2)
    dark = np.clip((190 - brightness) / 60, 0, 1)
    pixels[..., 3] *= dark
    pixels[..., :3] = 0
    icon = Image.fromarray(pixels.astype(np.uint8))
    icon = icon.crop(icon.getbbox())
    return icon.resize((round(icon.width * 44 / icon.height), 44), Image.LANCZOS)


def main():
    PARTS.mkdir(parents=True, exist_ok=True)
    source = clean(Image.open(ASSETS / "logo-source.png"))
    open_eye = only(source, OPEN)
    closed_eye = fit_closed_eye(source)

    waves = {name: piece_at(open_eye, point) for name, point in WAVES.items()}
    eye_and_rays = without(open_eye, waves.values())
    pupil, eye = cut_pupil(only(eye_and_rays, OPEN_EYE))
    parts = {"eye": eye, "pupil": pupil, "rays": paint(only(open_eye, RAYS), LIGHT_VIOLET)}
    for name, mask in waves.items():
        wave = Image.composite(open_eye, Image.new("RGBA", open_eye.size), mask)
        parts[name] = paint(wave, LIGHT_VIOLET)
    parts["closed"] = closed_eye
    for name, part in parts.items():
        part = part.crop(OPEN)
        height = round(part.height * NEW_WIDTH / part.width)
        part.resize((NEW_WIDTH, height), Image.LANCZOS).save(PARTS / f"{name}.png")

    on_square(open_eye, 1024, 0.94).save(ASSETS / "logo-open.png")
    on_square(source.crop(CLOSED), 1024, 0.94).save(ASSETS / "logo-closed.png")
    icon = make_app_icon(open_eye)
    icon.save(ASSETS / "desk-mentor.icns")
    icon.resize((512, 512), Image.LANCZOS).save(ASSETS / "app-icon.png")
    icon.resize((256, 256), Image.LANCZOS).save(ASSETS / "logo.png")
    make_menu_icon(eye_and_rays).save(ASSETS / "menu-bar.png")


if __name__ == "__main__":
    main()
