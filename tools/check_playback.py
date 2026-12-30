"""Qt integration test. Pass --hardware to additionally use the connected tracker."""
import sys
import subprocess
import time
import json
from pathlib import Path
import imageio_ffmpeg
from PySide6.QtCore import QTimer,QSettings,QEvent,Qt,QPointF
from PySide6.QtGui import QKeyEvent,QMouseEvent
from PySide6.QtWidgets import QApplication,QMessageBox
from tobii_video_lab.ui.main_window import MainWindow
from tobii_video_lab.ui.common import STYLE


def stimulus(folder,duration=7,audio="anullsrc=r=44100:cl=stereo"):
    folder.mkdir(exist_ok=True,parents=True)
    path=folder/"动态测试.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-y","-f","lavfi","-i",
        "testsrc2=size=640x360:rate=30","-f","lavfi","-i",audio,
        "-t",str(duration),"-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(path)],check=True)
    return path


def check():
    folder=Path("data")/f"M2-{time.time_ns()}"
    video=stimulus(folder)
    app=QApplication([])
    app.setOrganizationName("TVLTest")
    app.setApplicationName("TVLTest")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    settings=QSettings()
    settings.setValue("advance",0)
    settings.setValue("auto_full",False)
    settings.setValue("root",str(folder/"数据集"))
    w=MainWindow()
    assert not app.windowIcon().isNull()
    assert {16,32,48,256} <= {s.width() for s in w.windowIcon().availableSizes()}
    errors=[]
    saved=[]
    def handle(exc,value,tb):
        import traceback
        traceback.print_exception(exc,value,tb)
        errors.append(str(value))
    sys.excepthook=handle
    def poll():
        for dialog in app.topLevelWidgets():
            if isinstance(dialog,QMessageBox) and dialog.isVisible():
                print(dialog.windowTitle(),dialog.text())
                if "校验通过" in dialog.windowTitle():
                    saved.append(dialog.text())
                else:
                    errors.append(dialog.text())
                dialog.accept()
    timer=QTimer()
    timer.timeout.connect(poll)
    timer.start(50)
    w.show()
    exp=w.experiment
    def wait(condition,timeout=12):
        start=time.perf_counter()
        while not condition():
            app.processEvents()
            time.sleep(.003)
            assert not errors,errors
            assert time.perf_counter()-start < timeout,"timeout"
    def delay(sec):
        end=time.perf_counter()+sec
        wait(lambda:time.perf_counter()>=end)
    def key(k):
        target=w.focusWidget() or w
        for event_type in (QEvent.KeyPress,QEvent.KeyRelease):
            app.sendEvent(target,QKeyEvent(event_type,k,Qt.NoModifier))
        delay(.07)

    def full_screen(page):
        wait(lambda:w.presentation.page is page and w.isFullScreen(),3)
        delay(.2)
        c=page.canvas
        assert c.isVisible() and c.size()==w.screen().size(),(c.size(),w.screen().size())
        assert not w.buttons[1].isVisible()
        rect=c.physical()
        from tobii_video_lab.core.coords import letterbox
        expected=letterbox((0,0,*w.screen_size()),c.size_px)
        print("fullscreen",rect,"expected",expected,flush=True)
        assert max(abs(x-y) for x,y in zip(rect,expected))<2
        return rect

    def double_click(canvas):
        app.sendEvent(canvas,QMouseEvent(QEvent.MouseButtonDblClick,QPointF(50,50),
            QPointF(canvas.mapToGlobal(canvas.rect().center())),Qt.LeftButton,Qt.LeftButton,Qt.NoModifier))
        delay(.12)

    try:
        for mode in ([0,2] if "--hardware" in sys.argv else [0]):
            w.goto(0)
            w.device.mode.setCurrentIndex(mode)
            w.device.connect.click()
            wait(lambda:w.available() and w.backend.count>8)
            w.goto(1)
            exp.root.setText(str(folder/"数据集"))
            assert exp.subject.text()==f"sub-0{mode+1}",exp.subject.text()
            exp.load(video)
            wait(lambda:exp.digest and exp.p.hasVideo() and exp.p.hasAudio())
            delay(.3)
            if mode==0:
                from PySide6.QtGui import QImage
                from PySide6.QtCore import Qt
                import numpy as np
                canvas=exp.canvas
                original=canvas.image
                for size in [(640,360),(1440,1080),(720,1280)]:
                    canvas.size_px=size
                    canvas.image=QImage(*size,QImage.Format_RGB32)
                    canvas.image.fill(Qt.white)
                    raster=canvas.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
                    pixels=np.frombuffer(raster.bits(),dtype=np.uint8).reshape(raster.height(),raster.width(),4)
                    yy,xx=np.nonzero(pixels[:,:,0]>250)
                    rect=canvas.physical()
                    origin=canvas.mapToGlobal(canvas.rect().topLeft())-canvas.screen().geometry().topLeft()
                    dpr=canvas.devicePixelRatioF()
                    error=max(abs(xx.min()+origin.x()*dpr-rect[0]),abs(yy.min()+origin.y()*dpr-rect[1]),
                          abs(xx.max()-xx.min()+1-rect[2]),abs(yy.max()-yy.min()+1-rect[3]))
                    print("raster",size,"error px",error)
                    assert error<2
                canvas.image=original
                canvas.size_px=(640,360)
            exp.point.setChecked(True)
            exp.person[1].setText("26")
            exp.note.setText("第一段")
            exp.record.click()
            wait(lambda:exp.p.position()>400)
            exp.fullscreen.click()
            full_screen(exp)
            key(Qt.Key_S)
            assert exp.rec.segments.active,"S did not mark"
            wait(lambda:exp.p.position()>1000)
            key(Qt.Key_Space)
            assert not exp.p.isPlaying()
            delay(.3)
            key(Qt.Key_Space)
            assert exp.p.isPlaying()
            wait(lambda:exp.p.position()>1500)
            exp.seek(3000)
            wait(lambda:exp.p.position()>3700)
            key(Qt.Key_E)
            assert not exp.rec.segments.active
            key(Qt.Key_Escape)
            assert exp.rec and exp.p.isPlaying() and not w.isFullScreen()
            delay(.2)
            w.grab().save(str(folder/f"capture{mode}.png"))
            wait(lambda:exp.p.position()>4100)
            exp.record.click()
            wait(lambda:len(saved)>mode)
            run=exp.run
            assert exp.subject.text()==f"sub-0{mode+2}"
            assert not any(x.text() for x in exp.person) and not exp.note.text()
            assert exp.task.text()=="task-stim01" and exp.session.text()=="ses-01"
            events=[r["trial_type"] for r in run.read("events")]
            assert {"video_play","video_pause","video_resume","video_seek","segment_mark_start",
                    "segment_mark_end","recording_end"} <= set(events),events
            rows=run.read()
            assert events.count("video_rect_changed")>=2,events
            widths=[float(r["video_rect_w_px"]) for r in rows]
            assert max(widths)>min(widths)*1.3
            assert len(rows)>50 and exp.canvas.frames>45 and run.segments()
            assert any(r["video_time_s"]=="n/a" for r in rows)
            assert any(r["video_time_s"]!="n/a" and float(r["video_time_s"])>3 for r in rows)
            assert run.meta()["VideoMetadata"]["has_audio"]
            assert all(float(r["video_rect_w_px"])>0 for r in rows)
            import math
            errors_px=[]
            for r in rows:
                if r["validity"]=="1":
                    for axis,dim,res in (("x","w",640),("y","h",360)):
                        projected=float(r[f"video_rect_{axis}_px"])+float(r[f"gaze_video_{axis}_px"])*float(r[f"video_rect_{dim}_px"])/res
                        errors_px.append(abs(projected-float(r[f"gaze_screen_{axis}_px"])))
            if mode==0:
                assert max(errors_px)<2
                print("DPR",w.screen().devicePixelRatio(),"roundtrip error px",max(errors_px))
            print(mode,len(rows),exp.canvas.frames,events,run.meta()["ClockSyncSummary"])
            if mode==0:
                exp.auto_full.setChecked(True)
                exp.record.click()
                expected=full_screen(exp)
                wait(lambda:exp.p.position()>600)
                assert exp.rec
                key(Qt.Key_R)
                wait(lambda:len(saved)==2)
                assert not w.isFullScreen() and exp.subject.text()=="sub-03"
                assert exp.run.id.subject=="sub-02"
                assert np.allclose(exp.run.meta()["VideoRectScreenPx"],expected,atol=1.5),exp.run.meta()["VideoRectScreenPx"]
                assert all(abs(float(r["video_rect_w_px"])-expected[2])<2 for r in exp.run.read())
                exp.auto_full.setChecked(False)
                exp.advance.setCurrentIndex(1)
                exp.subject.setText("sub-01")
                exp.subject_changed()
                assert exp.session.text()=="ses-02"
                exp.advance.setCurrentIndex(2)
                exp.suggest()
                assert exp.task.text()=="task-stim02"
                exp.advance.setCurrentIndex(3)
                exp.suggest(completed=True)
                assert exp.task.text()=="task-stim02"
                exp.session.setText("ses-01")
                exp.task.setText("task-stim01")
                exp.advance.setCurrentIndex(0)
                exp.suggest()
                assert exp.subject.text()=="sub-03"
                print("Passed consecutive participants and full-screen start")
            if mode==0 and "--post" in sys.argv:
                w.goto(2)
                replay=w.replay
                replay.runbox.setCurrentIndex(0)
                replay.load_index(0)
                delay(.4)
                replay.interval(1)
                replay.segments.setCurrentIndex(1)
                replay.toggle()
                double_click(replay.canvas)
                full_screen(replay)
                key(Qt.Key_F11)
                assert not w.isFullScreen() and replay.p.isPlaying()
                replay.toggle()
                replay.save.click()
                wait(lambda:not w.locked,40)
                assert replay.result is not None,replay.message.text()
                w.grab().save(str(folder/"heat.png"))
                w.goto(3)
                w.export.selection.setChecked(True)
                w.export.start.click()
                wait(lambda:not w.locked,60)
                assert w.export.progress.value()==100,w.export.status.text()
                from tobii_video_lab.media.video_probe import probe
                output=next(run.visual.glob("*.mp4"))
                print("export",probe(output))
                if "--analysis" in sys.argv:
                    w.goto(4)
                    analysis=w.analysis
                    analysis.id.setText("test")
                    analysis.click(0,0)
                    analysis.click(640,360)
                    analysis.add()
                    w.grab().save(str(folder/"analysis.png"))
                    analysis.start.click()
                    wait(lambda:not w.locked,120)
                    assert analysis.report and analysis.report.exists(),analysis.message.text()
                    print("report",analysis.report)
        print("PASS",folder)
    finally:
        w.backend.stop()
        exp.p.stop()


if __name__=="__main__":
    check()
