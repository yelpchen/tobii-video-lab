@echo off
setlocal
set "PYTHONPATH=%~dp0src"
"%~dp0tobii_lab\Scripts\python.exe" -X utf8 -m tobii_video_lab.main
