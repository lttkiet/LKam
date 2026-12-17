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
set "ROOT=%~dp0"
set "SOURCE=%ROOT%build\Release\lkam_vcam_source.dll"
if not exist "%SOURCE%" (
  echo Missing %SOURCE%
  echo Build it first with native\windows\build_vcam.bat
  exit /b 1
)
set "TARGET=%ProgramData%\LKam"
if not exist "%TARGET%" mkdir "%TARGET%"
copy /Y "%SOURCE%" "%TARGET%\lkam_vcam_source.dll" >nul
if errorlevel 1 exit /b 1
icacls "%TARGET%" /grant "*S-1-1-0:(OI)(CI)(RX)" >nul
icacls "%TARGET%\lkam_vcam_source.dll" /grant "*S-1-1-0:(RX)" >nul
set "CLSID={8E6A1D44-2C3B-4F6A-9D1E-7A5B3C9F2E10}"
reg add "HKLM\Software\Classes\CLSID\%CLSID%\InProcServer32" /ve /t REG_SZ /d "%TARGET%\lkam_vcam_source.dll" /f >nul
if errorlevel 1 exit /b 1
reg add "HKLM\Software\Classes\CLSID\%CLSID%\InProcServer32" /v ThreadingModel /t REG_SZ /d Both /f >nul
if errorlevel 1 exit /b 1
echo Installed native LKam virtual camera source to %TARGET%
