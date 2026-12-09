@echo off
setlocal
pushd "%~dp0"
set "PYTHONPATH="
set "PYTHONHOME="
set "PATH=%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\Wbem"
"%~dp0MechanicalCurveStudio.exe" --self-test --require-frozen
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" (echo SELF-TEST PASSED) else (echo SELF-TEST FAILED)
popd
pause
exit /b %RC%
