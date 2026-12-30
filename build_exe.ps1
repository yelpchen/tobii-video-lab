param([switch]$SkipSync)
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $env:UV_PROJECT_ENVIRONMENT = "tobii_lab"
    if (!$SkipSync) {
        uv sync --managed-python --python 3.11 --locked
        if ($LASTEXITCODE) { throw "Dependency setup failed" }
    }
    & .\tobii_lab\Scripts\python.exe -X utf8 tools\build_icon.py
    if ($LASTEXITCODE) { throw "Icon rendering failed" }
    & .\tobii_lab\Scripts\python.exe -X utf8 -m PyInstaller --noconfirm --clean TobiiVideoLab.spec
    if ($LASTEXITCODE) { throw "PyInstaller failed" }
    $root = Join-Path $PSScriptRoot "dist\TobiiVideoLab"
    foreach ($file in @("TobiiVideoLab.exe","_internal\assets\TobiiVideoLab.ico","_internal\configs\default_config.yaml",
                       "_internal\PySide6\plugins\multimedia\ffmpegmediaplugin.dll",
                       "_internal\imageio_ffmpeg\binaries\ffmpeg*.exe")) {
        if (!(Test-Path (Join-Path $root $file))) { throw "Missing $file" }
    }
    if (Get-ChildItem $root -Recurse -Filter "tobii_stream_engine.dll") { throw "Unexpected Tobii DLL" }
    Write-Output "Build verified: $root\TobiiVideoLab.exe"
} finally {
    Pop-Location
}
