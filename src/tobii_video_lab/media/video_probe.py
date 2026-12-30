from pathlib import Path
import subprocess
import cv2
import imageio_ffmpeg
from ..storage.bids_writer import sha256


def ffmpeg():
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe(path):
    path=Path(path)
    cap=cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError(f"无法打开视频 {path}")
        width,height,fps,frames=[cap.get(key) for key in (
            cv2.CAP_PROP_FRAME_WIDTH,cv2.CAP_PROP_FRAME_HEIGHT,cv2.CAP_PROP_FPS,cv2.CAP_PROP_FRAME_COUNT)]
    finally:
        cap.release()
    info=subprocess.run([ffmpeg(),"-hide_banner","-i",str(path)],capture_output=True,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    details=info.stderr.decode("utf-8","replace")
    return dict(filename=path.name,source=str(path.resolve()),width_px=int(width),height_px=int(height),
                fps=fps,duration_s=frames/fps,has_audio="Audio:" in details,sha256=sha256(path),
                h264="Video: h264" in details,yuv420p="yuv420p" in details)
