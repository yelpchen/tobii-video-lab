import subprocess
import sys
from pathlib import Path
import time
import os
from tobii_video_lab.storage.bids_writer import finalize
from tobii_video_lab.storage.bids_loader import find_runs
from tobii_video_lab.backends import _stream_engine as se
from tobii_video_lab.backends.tobii_stream_engine import TobiiStreamEngineBackend

def test_abrupt_exit(tmp_path):
    script="""
from pathlib import Path
import sys,os,time
from tobii_video_lab.storage.bids_loader import Run,RunID
from tobii_video_lab.core.recorder import Recorder
from tobii_video_lab.core.coords import Geometry
from tobii_video_lab.backends.mock_backend import MockGazeBackend
b=MockGazeBackend().start()
b.ready.wait(1)
run=Run(Path(sys.argv[1]),RunID(subject='sub-01',session='ses-01',task='task-01'))
r=Recorder(b,run,Geometry((1920,1080),(597,336),(640,360),(0,0,1920,1080)),
           dict(fps=30,filename="test.mp4"))
r.event("video_play",0)
time.sleep(1.3)
os._exit(23)
"""
    root=tmp_path/"数据"/"被试一"
    env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1]/"src"))
    result=subprocess.run([sys.executable,"-c",script,str(root)],env=env,timeout=15)
    assert result.returncode==23
    files=list(root.rglob("*.tsv.tmp"))
    assert len(files)==3
    for file in files:
        finalize(file,True)
    run=next(find_runs(root))
    assert run.meta()["Recovered"] and len(run.read())>50
    assert run.read("headpose") and run.read("events")
    assert not list(root.rglob("*.tmp"))


def test_disconnect_callback_cleanup(monkeypatch):
    released=[]
    class Interrupted:
        version=se.VERSION
        def bind(self,*args):
            pass
        def subscribe(self,dev,name,fn):
            return fn
        def call(self,name,*args):
            if name=="enumerate_local_device_urls":
                args[1](b"tobii://mock",None)
            if name=="stream_supported":
                args[2]._obj.value=1
            if name=="device_process_callbacks":
                raise se.EngineError(name,5,"USB disconnected")
            if name.endswith(("_unsubscribe","_destroy")):
                released.append(name)
    monkeypatch.setattr(se,"Engine",Interrupted)
    backend=TobiiStreamEngineBackend().start()
    backend.worker.join(1)
    assert "USB disconnected" in backend.error and not backend.worker.is_alive()
    assert released[-2:]==["device_destroy","api_destroy"] and len(released)==7
