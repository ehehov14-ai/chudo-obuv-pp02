"""Общее оформление, изображения и форматирование значений."""

from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QLabel, QPushButton

root = Path(__file__).resolve().parents[1]
resources = root / "resources"


def money(value):
    value = format(value, ",.2f").replace(",", " ").replace(".", ",")
    return value.removesuffix(",00") + " ₽"


def pairs(count):
    if 11 <= count % 100 <= 14:
        ending = "пар"
    elif count % 10 == 1:
        ending = "пара"
    elif count % 10 in (2, 3, 4):
        ending = "пары"
    else:
        ending = "пар"
    return f"{count} {ending}"


def label(text, style="", wrap=False):
    widget = QLabel(str(text))
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


def button(text, action, style=""):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(lambda: action())
    return widget


def photo(filename, width, height):
    # В каталоге хранятся только имена файлов из папки ресурсов.
    path = resources / Path(filename or "picture.png").name
    image = QPixmap(str(path))
    if image.isNull():
        image = QPixmap(str(resources / "picture.png"))
    frame = label("", "photo")
    frame.setAlignment(Qt.AlignCenter)
    frame.setFixedHeight(height)
    frame.setPixmap(image.scaled(width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return frame
