"""Qt integration test. Pass --hardware to additionally use the connected tracker."""
import sys
import subprocess
import time
import json
from pathlib import Path
import imageio_ffmpeg
from PySide6.QtCore import QTimer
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
    w=MainWindow()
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
    try:
        for mode in ([0,2] if "--hardware" in sys.argv else [0]):
            w.goto(0)
            w.device.mode.setCurrentIndex(mode)
            w.device.connect.click()
            wait(lambda:w.available() and w.backend.count>8)
            w.goto(1)
            exp.root.setText(str(folder/"数据集"))
            exp.subject.setText(f"sub-0{mode+1}")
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
            exp.record.click()
            wait(lambda:exp.p.position()>400)
            exp.mark_button.click()
            wait(lambda:exp.p.position()>1000)
            exp.play.click()
            delay(.5)
            exp.play.click()
            wait(lambda:exp.p.position()>1500)
            exp.seek(3000)
            wait(lambda:exp.p.position()>3700)
            exp.mark_button.click()
            w.grab().save(str(folder/f"capture{mode}.png"))
            wait(lambda:exp.p.position()>4100)
            exp.record.click()
            wait(lambda:len(saved)>mode//2)
            run=exp.run
            events=[r["trial_type"] for r in run.read("events")]
            assert {"video_play","video_pause","video_resume","video_seek","segment_mark_start",
                    "segment_mark_end","recording_end"} <= set(events),events
            rows=run.read()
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
            if mode==0 and "--post" in sys.argv:
                w.goto(2)
                replay=w.replay
                delay(.4)
                replay.interval(1)
                replay.segments.setCurrentIndex(1)
                replay.toggle()
                delay(.4)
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
