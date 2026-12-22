"""Makes every logo file from the four pictures in assets/logo-source.

Run it again only when the logo changes:   .venv/bin/python tools/make_logo.py

The pictures show the same eye at the same place, on a green background:
    open.jpg    the normal eye             empty.jpg   without the pupil
    closed.jpg  with the lid down          happy.jpg   with the lower lid up
We remove the green and cut out layers. The app puts the layers on top of each other, so the
eye can look around, blink and smile without a jump.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SOURCE = ASSETS / "logo-source"
LAYERS = ASSETS / "logo-parts"

PUPIL_MIDDLE = (512, 512)     # in the source pictures, which are 1024 pixels wide
PUPIL_RADIUS = 161
PUPIL_COLOUR = (38, 12, 30)
EDGE = 7                      # cut away this much of the edge, because green light falls on it
SHADOW_ROOM = 0.08            # logo.py needs the same number
LAYER_WIDTH = 480             # the eye is shown at about 47 points, so this is enough
AUBERGINE, DARK = (48, 10, 36), (30, 30, 30)


def load(name):
    return Image.open(SOURCE / f"{name}.jpg").convert("RGB")


def find_eye(picture):
    """A mask that is white where the eye is, and black where the green background is."""
    red, green, blue = np.asarray(picture, dtype=int).transpose(2, 0, 1)
    is_eye = green - np.maximum(red, blue) < 40
    is_eye[int(len(is_eye) * 0.85):] = False  # there is only background down there
    mask = Image.fromarray((is_eye * 255).astype(np.uint8))
    return mask.filter(ImageFilter.MinFilter(EDGE)).filter(ImageFilter.GaussianBlur(1))


def without_green_light(picture):
    pixels = np.asarray(picture).copy()
    pixels[..., 1] = np.minimum(pixels[..., 1], np.maximum(pixels[..., 0], pixels[..., 2]))
    return Image.fromarray(pixels)


def smooth(mask, amount=5):
    """Round off a rough edge."""
    soft = mask.filter(ImageFilter.GaussianBlur(amount))
    return soft.point(lambda value: 255 if value > 127 else 0)


def find_opening(empty):
    """The white of the eye: everything bright that belongs to the middle."""
    is_bright = np.asarray(empty).min(axis=2) > 120
    mask = Image.fromarray((is_bright * 255).astype(np.uint8)).copy()
    ImageDraw.floodfill(mask, PUPIL_MIDDLE, 128)
    return smooth(mask.point(lambda value: 255 if value == 128 else 0))


def find_lower_lid(happy, open_eye):
    """Where the smile is not the same as the normal eye."""
    change = np.asarray(ImageChops.difference(happy, open_eye)).max(axis=2) > 24
    change[:560] = False
    change &= np.asarray(happy).min(axis=2) < 150  # the lid is never white
    mask = Image.fromarray((change * 255).astype(np.uint8))
    return smooth(mask.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.MinFilter(15)), 4)


def cut(picture, mask):
    layer = picture.convert("RGBA")
    layer.putalpha(mask)
    return layer


def round_mask(size, middle, radius):
    big = Image.new("L", (size[0] * 4, size[1] * 4))
    box = [(middle[0] - radius) * 4, (middle[1] - radius) * 4,
           (middle[0] + radius) * 4, (middle[1] + radius) * 4]
    ImageDraw.Draw(big).ellipse(box, fill=255)
    return big.resize(size, Image.LANCZOS)


def remove_bars(picture):
    """The pupil without its three bars. The app draws them itself, so they can move."""
    pixels = np.asarray(picture, dtype=int)
    is_bar = pixels[..., 0] - pixels[..., 2] > 26
    mask = Image.fromarray((is_bar * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(13))
    return Image.composite(Image.new("RGB", picture.size, PUPIL_COLOUR), picture,
                           mask.filter(ImageFilter.GaussianBlur(5)))


def make_shadow(shape):
    """A soft black copy of the eye, with SHADOW_ROOM of free space on each side."""
    room = round(shape.width * SHADOW_ROOM)
    big = Image.new("L", (shape.width + 2 * room, shape.height + 2 * room))
    big.paste(shape, (room, room))
    big = big.filter(ImageFilter.GaussianBlur(room / 3)).point(lambda value: value * 0.45)
    return cut(Image.new("RGB", big.size), big)


def on_square(picture, size, part):
    """Put the picture in the middle of a transparent square."""
    picture = picture.crop(picture.getbbox())
    scale = size * part / max(picture.size)
    picture = picture.resize((round(picture.width * scale), round(picture.height * scale)),
                             Image.LANCZOS)
    square = Image.new("RGBA", (size, size))
    square.alpha_composite(picture, ((size - picture.width) // 2, (size - picture.height) // 2))
    return square


def make_app_icon(eye):
    """The icon for Spotlight and the Dock: the eye on a dark tile in our own colours."""
    size, edge = 1024, 100
    mask = Image.new("L", (size * 2, size * 2))
    ImageDraw.Draw(mask).rounded_rectangle([edge * 2] * 2 + [(size - edge) * 2] * 2, 370, fill=255)
    change = np.linspace(0, 1, size)[:, None, None]
    colours = np.array(AUBERGINE) * (1 - change) + np.array(DARK) * change
    tile = Image.fromarray(np.broadcast_to(colours, (size, size, 3)).astype(np.uint8))
    icon = cut(tile, mask.resize((size, size), Image.LANCZOS))
    icon.alpha_composite(on_square(eye, size, 0.62))
    return icon


def make_menu_icon(eye, opening):
    """One colour for the Mac's menu bar: the ring of the eye and the pupil with three gaps."""
    icon = ImageChops.subtract(eye, opening)
    pupil = round_mask(eye.size, PUPIL_MIDDLE, 140)
    draw = ImageDraw.Draw(pupil)
    for x, half in ((-62, 42), (0, 84), (62, 42)):
        middle = PUPIL_MIDDLE[0] + x
        draw.rounded_rectangle([middle - 18, 512 - half, middle + 18, 512 + half], 18, fill=0)
    shape = ImageChops.lighter(icon, pupil)
    result = cut(Image.new("RGB", shape.size), shape).crop(shape.getbbox())
    return result.resize((round(result.width * 32 / result.height), 32), Image.LANCZOS)


def main():
    LAYERS.mkdir(parents=True, exist_ok=True)
    open_eye, empty, closed, happy = (load(name) for name in ("open", "empty", "closed", "happy"))
    eye = find_eye(empty)
    opening = find_opening(empty)
    lower_lid = ImageChops.multiply(find_lower_lid(happy, open_eye), eye)
    soft = ImageFilter.GaussianBlur(1.2)

    layers = {
        "body": cut(without_green_light(empty), eye),
        "opening": cut(empty, opening.filter(soft)),
        "pupil": cut(remove_bars(open_eye), round_mask(eye.size, PUPIL_MIDDLE, PUPIL_RADIUS - 1)),
        "lid": cut(without_green_light(closed), opening.filter(ImageFilter.MaxFilter(5)).filter(soft)),
        "smile": cut(without_green_light(happy), lower_lid.filter(soft)),
    }
    box = eye.getbbox()
    size = LAYER_WIDTH, round((box[3] - box[1]) * LAYER_WIDTH / (box[2] - box[0]))
    for name, layer in layers.items():
        layer.crop(box).resize(size, Image.LANCZOS).save(LAYERS / f"{name}.png", optimize=True)
    make_shadow(eye.crop(box).resize(size, Image.LANCZOS)).save(LAYERS / "shadow.png")
    print("shape of the eye:", size)

    whole = cut(without_green_light(open_eye), eye)
    icon = make_app_icon(whole)
    icon.save(ASSETS / "desk-mentor.icns")
    icon.resize((512, 512), Image.LANCZOS).save(ASSETS / "app-icon.png")
    on_square(whole, 512, 0.98).save(ASSETS / "logo.png", optimize=True)
    make_menu_icon(eye, opening).save(ASSETS / "menu-bar.png")


if __name__ == "__main__":
    main()
