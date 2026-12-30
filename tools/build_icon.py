"""Render the hand-authored vector into a multi-resolution Windows icon."""
import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ART = Path(__file__).resolve().parents[1] / "assets" / "TobiiVideoLab.svg"
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def render(svg, side):
    canvas = QImage(side*4, side*4, QImage.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    svg.render(painter)
    painter.end()
    image = canvas.scaled(side, side, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not image.save(buf, "PNG"):
        raise OSError("Cannot encode icon frame")
    return bytes(buf.data())


def build():
    svg = QSvgRenderer(str(ART))
    if not svg.isValid():
        raise ValueError(ART)
    directory = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    offset = 6 + 16*len(SIZES)
    frames = bytearray()
    for side in SIZES:
        data = render(svg, side)
        # ICO uses zero to represent the 256 px frame.
        n = side % 256
        directory.extend(struct.pack("<BBBBHHII", n, n, 0, 0, 1, 32, len(data), offset+len(frames)))
        frames.extend(data)
    ART.with_suffix(".ico").write_bytes(directory + frames)
    ART.with_suffix(".png").write_bytes(render(svg, 256))


if __name__ == "__main__":
    build()
