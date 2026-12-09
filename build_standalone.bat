@echo off
setlocal
pushd "%~dp0"
python -c "import sys,struct;sys.exit(not ((3,10)<=sys.version_info[:2]<=(3,14) and struct.calcsize('P')==8))" >nul 2>&1
if not errorlevel 1 goto python_found
py -3.12 -c "import struct,sys;sys.exit(struct.calcsize('P')!=8)" >nul 2>&1
if not errorlevel 1 goto py312_found
py -3 -c "import sys,struct;sys.exit(not ((3,10)<=sys.version_info[:2]<=(3,14) and struct.calcsize('P')==8))" >nul 2>&1
if not errorlevel 1 goto py_found
echo Install 64-bit CPython 3.12 on this BUILD machine only. The finished app will not require it.
set "RC=1"
goto done
:python_found
python build_windows.py %*
set "RC=%ERRORLEVEL%"
goto done
:py312_found
py -3.12 build_windows.py %*
set "RC=%ERRORLEVEL%"
goto done
:py_found
py -3 build_windows.py %*
set "RC=%ERRORLEVEL%"
:done
if not "%RC%"=="0" echo BUILD FAILED - check the error above and build logs.
popd
pause
exit /b %RC%
