@echo off
setlocal
net session >nul 2>&1
if errorlevel 1 (
  echo Please run this script as Administrator.
  exit /b 1
)
set "CLSID={8E6A1D44-2C3B-4F6A-9D1E-7A5B3C9F2E10}"
reg delete "HKLM\Software\Classes\CLSID\%CLSID%" /f >nul 2>&1
set "TARGET=%ProgramData%\LKam"
if exist "%TARGET%\lkam_vcam_source.dll" del /f "%TARGET%\lkam_vcam_source.dll"
echo Uninstalled native LKam virtual camera source
