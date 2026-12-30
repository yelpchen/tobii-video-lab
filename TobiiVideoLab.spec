# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import imageio_ffmpeg
import PySide6

base = Path(SPECPATH)
qt = Path(PySide6.__file__).parent
icon = str(base / "assets" / "TobiiVideoLab.ico")
codec = Path(imageio_ffmpeg.get_ffmpeg_exe())
assert codec.parent.name == "binaries", "Bundled imageio-ffmpeg required"
binaries = [(str(codec), "imageio_ffmpeg/binaries")]
binaries += [(str(f), "PySide6/plugins/multimedia") for f in (qt/"plugins/multimedia").glob("*.dll")]
for pattern in ("avcodec-*.dll","avformat-*.dll","avutil-*.dll","swresample-*.dll","swscale-*.dll"):
    binaries += [(str(f), "PySide6") for f in qt.glob(pattern)]
a = Analysis([str(base/"tools/entrypoint.py")],
    pathex=[str(base/"src"),str(base/"tools")],
    binaries=binaries, datas=[(str(base/"configs"),"configs"),(icon,"assets")],
    hiddenimports=["matplotlib.backends.backend_agg","matplotlib.backends.backend_pdf",
                   "matplotlib.backends.backend_svg","scipy.special._ufuncs"],
    hookspath=[], hooksconfig={"matplotlib":{"backends":["Agg"]}}, runtime_hooks=[],
    excludes=["tkinter","PySide6.QtWebEngineCore","PySide6.QtWebEngineWidgets",
              "IPython","pytest","pandas","pyqtgraph"], noarchive=False)
assert not any("tobii_stream_engine.dll" in item[0].lower() for item in a.binaries)
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,[],exclude_binaries=True,name="TobiiVideoLab",icon=icon,
          debug=False,strip=False,upx=False,console=False)
coll = COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name="TobiiVideoLab")
