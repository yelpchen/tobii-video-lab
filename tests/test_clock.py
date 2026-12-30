from tobii_video_lab.core.clock import ClockSync

def test_transitions():
    c = ClockSync()
    for tick,kind,s in [(0,"video_play",0),(100000,"frame_changed",.08),
                        (200000,"video_pause",.18),(250000,"video_seek",5),
                        (300000,"video_resume",5),(400000,"video_seek",1)]:
        c.mark(kind,s,(0,0,100,100),tick)
    assert c.lookup(50000)[0] == .04
    assert c.lookup(220000)[0] is c.lookup(260000)[0] is None
    assert c.lookup(350000)[0] == 5.05
    assert c.lookup(410000)[0] == 1.01

def test_frame_comparison_after_seek():
    clock=ClockSync()
    rect=(1,2,3,4)
    clock.mark("video_play",0,rect,0)
    assert clock.presented(5) is None
    clock.mark("frame_changed",.033,rect,33000)
    clock.mark("segment_mark_start",.04,rect,40000)
    assert clock.presented(42000)==.033
    clock.mark("video_seek",12,rect,43000)
    assert clock.presented(45000) is None
    clock.mark("frame_changed",12.033,rect,73000)
    assert clock.presented(80000)==12.033
