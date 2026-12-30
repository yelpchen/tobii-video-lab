$ErrorActionPreference = 'Stop'
$env:PYTHONPATH = Join-Path $PSScriptRoot 'src'
& (Join-Path $PSScriptRoot 'tobii_lab\Scripts\python.exe') -X utf8 -m tobii_video_lab.main
