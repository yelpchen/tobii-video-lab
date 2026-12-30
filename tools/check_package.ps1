param([string]$Scale="1",[switch]$Hardware)
$ErrorActionPreference = "Stop"
$base = Split-Path $PSScriptRoot
$dir = Join-Path $base ("data\clean-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
$exe = Join-Path $base "dist\TobiiVideoLab\TobiiVideoLab.exe"
$info = New-Object System.Diagnostics.ProcessStartInfo
$info.FileName = $exe
$info.Arguments = "--self-test"
if ($Hardware) { $info.Arguments += " --hardware" }
$info.UseShellExecute = $false
$info.CreateNoWindow = $true
$info.WorkingDirectory = $dir
$info.EnvironmentVariables.Clear()
foreach ($key in @("SystemRoot","SystemDrive","WINDIR","TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA",
                  "PROGRAMDATA","COMSPEC","USERNAME","HOMEDRIVE","HOMEPATH","ProgramFiles","ProgramFiles(x86)")) {
    $info.EnvironmentVariables[$key] = [Environment]::GetEnvironmentVariable($key)
}
$info.EnvironmentVariables["PATH"] = "$env:SystemRoot\System32;$env:SystemRoot"
$info.EnvironmentVariables["QT_SCALE_FACTOR"] = $Scale
$process = [Diagnostics.Process]::Start($info)
Write-Output $dir
if (!$process.WaitForExit(240000)) {
    $process.Kill()
    throw "Packaged self-test timed out"
}
Get-Content (Join-Path $dir "self-test.log") -Encoding utf8 -Tail 22
if ($process.ExitCode -ne 0) {throw "Self-test failed with exit code $($process.ExitCode)"}
if (!(Select-String -Path (Join-Path $dir "self-test.log") -Pattern "^PASS ")) {throw "Missing PASS"}
