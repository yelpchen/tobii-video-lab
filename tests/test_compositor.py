import numpy as np
import pytest
from threading import Event
from tools.check_playback import stimulus
from tobii_video_lab.media.compositor import compose,Layers,probe
from tobii_video_lab.media.frame_cache import Track
from tobii_video_lab.analysis.heatmap import generate
from types import SimpleNamespace


def test_export(tmp_path):
    video=stimulus(tmp_path,2,"anoisesrc=color=pink:amplitude=0.1:sample_rate=44100")
    track=Track.__new__(Track)
    track.path=video
    track.video=probe(video)
    track.fps,track.size,track.duration=30,(640,360),2
    track.segments=[]
    track.run=SimpleNamespace(visual=tmp_path)
    track.t=track.g=np.arange(0,2,.02)
    track.good=track.data=np.array([[t,230,125,1,1,0,0,t*1e6,650,650,1024,576] for t in track.t])
    generate(track,0,2,20,"px",True,"平均帧",save=True)
    for file in (tmp_path/"heatmaps").glob("*.npy"):
        mat=np.load(file)
        assert mat.shape==(360,640) and np.isfinite(mat).all() and 0<=mat.min()<=mat.max()<=1
        if "probability" in file.name:
            assert mat.sum()==pytest.approx(1)
    for a,b in [(0,2),(.3,1.4)]:
        result=probe(compose(track,tmp_path/"out.mp4",a,b,Layers(window_s=.5)))
        assert result["h264"] and result["has_audio"] and result["yuv420p"]
        assert (result["width_px"],result["height_px"],result["fps"])==(640,360,30)
        assert abs(result["duration_s"]-(b-a))<.2
    import subprocess
    from tobii_video_lab.media.video_probe import ffmpeg
    audio=subprocess.check_output([ffmpeg(),"-loglevel","error","-i",str(tmp_path/"out.mp4"),
                                   "-vn","-ac","1","-ar","44100","-f","f32le","pipe:1"])
    pcm=np.frombuffer(audio,np.float32)
    assert abs(len(pcm)/44100-1.1)<.1 and np.std(pcm)>.001
    cancel=Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        compose(track,tmp_path/"cancel.mp4",cancel=cancel)
    assert not list(tmp_path.glob("*.part.mp4"))
