@echo off
setlocal
set "ROOT=%~dp0"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq tokens=*" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSINSTALL=%%i"
if not defined VSINSTALL (
  echo Visual Studio C++ build tools not found.
  exit /b 1
)
call "%VSINSTALL%\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
if not exist "%ROOT%build\Release" mkdir "%ROOT%build\Release"
if not exist "%ROOT%build\obj" mkdir "%ROOT%build\obj"
cl /nologo /LD /O2 /std:c++17 /EHsc /DUNICODE /D_UNICODE /Fo"%ROOT%build\obj\\" ^
  "%ROOT%lkam_vcam_source.cpp" ^
  /Fe:"%ROOT%build\Release\lkam_vcam_source.dll" ^
  /link /EXPORT:DllGetClassObject /EXPORT:DllCanUnloadNow ^
  mfplat.lib mfuuid.lib mfsensorgroup.lib ole32.lib advapi32.lib propsys.lib user32.lib
if errorlevel 1 exit /b 1
echo Built: %ROOT%build\Release\lkam_vcam_source.dll
