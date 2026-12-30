from PySide6.QtCore import QSize
from PySide6.QtGui import QImageReader
from PySide6.QtSvg import QSvgRenderer

from tobii_video_lab.settings import ICON
from tools.build_icon import SIZES, render


def test_windows_icon_matches_vector():
    source = QSvgRenderer(str(ICON.with_suffix(".svg")))
    assert source.isValid()
    reader = QImageReader(str(ICON))
    assert reader.imageCount() == len(SIZES)
    for index, size in enumerate(SIZES):
        assert reader.jumpToImage(index)
        frame = reader.read()
        assert frame.size() == QSize(size, size)
        assert frame.pixelColor(0, 0).alpha() == 0
        assert frame.pixelColor(size // 2, size // 2).alpha() == 255
        assert render(source, size) in ICON.read_bytes()
    assert ICON.with_suffix(".png").read_bytes() == render(source, 256)
