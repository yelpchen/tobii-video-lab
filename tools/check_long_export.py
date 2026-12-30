from pathlib import Path
import sys
import ctypes as c
import time
import json
from tobii_video_lab.media.frame_cache import Track
from tobii_video_lab.storage.bids_loader import find_runs
from tobii_video_lab.media.compositor import compose
from tobii_video_lab.media.video_probe import probe


def memory():
    class Counters(c.Structure):
        _fields_=[("cb",c.c_ulong),("faults",c.c_ulong),("peak",c.c_size_t),
                  ("working",c.c_size_t),("other",c.c_size_t*6)]
    info=Counters()
    if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1),c.byref(info),c.sizeof(info)):
        raise c.WinError()
    return round(info.working/2**20,2)


if __name__=="__main__":
    root=Path(sys.argv[1])
    track=Track(next(find_runs(root)))
    samples=[]
    def progress(pct,text):
        if not samples or pct>=samples[-1][0]+5:
            samples.append((pct,memory()))
            print(*samples[-1],flush=True)
    output=compose(track,track.run.visual/"soak_overlay.mp4",progress=progress)
    meta=probe(output)
    assert meta["has_audio"] and meta["duration_s"]>=300 and meta["h264"] and meta["yuv420p"]
    spread=max(v for _,v in samples[2:])-min(v for _,v in samples[2:])
    print("working set range after warmup MiB",spread)
    assert spread<100
    (root/"memory.json").write_text(json.dumps(dict(samples=samples,range_mib=spread)))
