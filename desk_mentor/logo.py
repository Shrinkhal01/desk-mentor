"""LOGO: a mouse pointer with one eye. The eye shows what the mentor is doing."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap

AUBERGINE = "#300A24"
ORANGE = "#E95420"
WHITE = "#F2F2F2"

# The pointer, drawn on a square of 100 x 100.
CORNERS = [(14, 10), (86, 47), (56, 58), (43, 90)]
EYE = QPointF(44, 44)
EYE_SIZE = 17

CLOSED = ("off", "closed")


def pointer_shape():
    path = QPainterPath(QPointF(*CORNERS[0]))
    for corner in CORNERS[1:]:
        path.lineTo(QPointF(*corner))
    path.closeSubpath()
    return path


def draw_logo(painter, box, state="watching", moment=0.0, color=ORANGE, eye_color=WHITE,
              pupil_color=AUBERGINE):
    """Draw it inside box. moment is the time in seconds, and it moves the eye."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(box.topLeft())
    painter.scale(box.width() / 100, box.height() / 100)

    round_pen = QPen(QColor(color), 12, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(round_pen)
    painter.setBrush(QColor(color))
    painter.drawPath(pointer_shape())

    openness, look_x, look_y = eye_position(state, moment)
    painter.setPen(Qt.NoPen)
    if openness < 0.15:
        painter.setPen(QPen(QColor(eye_color), 6, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(EYE.x() - 13, EYE.y()), QPointF(EYE.x() + 13, EYE.y()))
    else:
        painter.setBrush(QColor(eye_color))
        painter.drawEllipse(EYE, EYE_SIZE, EYE_SIZE * openness)
        painter.setBrush(QColor(pupil_color))
        pupil = QPointF(EYE.x() + look_x * 6, EYE.y() + look_y * 6)
        painter.drawEllipse(pupil, 7, 7 * min(1, openness * 1.2))
    painter.restore()


def eye_position(state, moment):
    """Return how open the eye is (0 to 1), and where it looks (-1 to 1)."""
    if state in CLOSED:
        return 0, 0, 0
    if state in ("thinking", "preparing"):  # looks up, from side to side
        return 1, math.sin(moment * 3), -0.7
    if state in ("looking", "working"):     # reads your screen, line by line
        return 1, (moment * 1.6 % 1) * 2 - 1, 0.4
    blinking = moment % 4 > 3.85
    return (0 if blinking else 1), 0.25, 0.15


def logo_image(size, background=None, **options):
    """The logo as a picture. With a background it has a square tile behind it."""
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    box = QRectF(0, 0, size, size)
    if background:
        edge = size * 0.08  # Mac icons leave some free space around the tile
        tile = box.adjusted(edge, edge, -edge, -edge)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(tile, size * 0.18, size * 0.18)
        space = tile.width() * 0.17
        box = tile.adjusted(space, space, -space, -space)
    draw_logo(painter, box, **options)
    painter.end()
    return image


def app_icon():
    return QIcon(QPixmap.fromImage(logo_image(512, background=AUBERGINE)))


def menu_bar_icon():
    """One colour, so the Mac can make it black or white to match the menu bar."""
    image = logo_image(44, color="#000000", eye_color="#000000", pupil_color="#000000")
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setCompositionMode(QPainter.CompositionMode_Clear)  # cut the eye out
    painter.setBrush(Qt.black)
    painter.setPen(Qt.NoPen)
    center = QPointF(EYE.x() * 0.44, EYE.y() * 0.44)
    painter.drawEllipse(center, 6.4, 6.4)
    painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
    painter.drawEllipse(center, 2.8, 2.8)
    painter.end()
    icon = QIcon(QPixmap.fromImage(image))
    icon.setIsMask(True)
    return icon
