"""Windowed executable entry, including an opt-in packaged integration test."""
import multiprocessing
import sys
import os
from pathlib import Path
import traceback


def launch():
    test="--self-test" in sys.argv
    logdir=Path.cwd() if test else Path(os.environ["LOCALAPPDATA"])/"TobiiVideoLab"
    logdir.mkdir(exist_ok=True,parents=True)
    log=logdir/("self-test.log" if test else "application.log")
    sys.stdout=sys.stderr=log.open("w",encoding="utf-8",buffering=1)
    try:
        from tobii_video_lab.settings import defaults
        print("config",defaults()["export"])
        if test:
            from check_playback import check
            sys.argv.extend(["--post","--analysis"])
            check()
            return 0
        from tobii_video_lab.main import main
        return main()
    except Exception:
        traceback.print_exc()
        if not test:
            from ctypes import windll
            windll.user32.MessageBoxW(0,"启动失败，请查看日志\n"+str(log),"TobiiVideoLab",16)
        return 1


if __name__=="__main__":
    multiprocessing.freeze_support()
    sys.exit(launch())
