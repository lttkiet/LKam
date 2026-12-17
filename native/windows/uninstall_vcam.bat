@echo off
setlocal
net session >nul 2>&1
if not errorlevel 1 goto :elevated
echo Requesting administrator privileges...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $p = Start-Process -FilePath '%~f0' -Verb RunAs -Wait -PassThru; exit $p.ExitCode } catch { exit 1 }"
if errorlevel 1 (
  echo Elevation failed or was cancelled.
  exit /b 1
)
exit /b 0
:elevated
set "CLSID={8E6A1D44-2C3B-4F6A-9D1E-7A5B3C9F2E10}"
reg delete "HKLM\Software\Classes\CLSID\%CLSID%" /f >nul 2>&1
set "TARGET=%ProgramData%\LKam"
if exist "%TARGET%\lkam_vcam_source.dll" del /f "%TARGET%\lkam_vcam_source.dll"
echo Uninstalled native LKam virtual camera source
