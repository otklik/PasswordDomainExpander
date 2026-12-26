@echo off
setlocal
pushd "%~dp0" || goto fail
py -3 -I -c "import tkinter,sys;sys.exit(sys.version_info < (3,10))" >nul 2>nul
if errorlevel 1 goto fallback
py -3 -E -s -B "%~dp0app.py"
goto done
:fallback
python -E -s -B "%~dp0app.py"
:done
if errorlevel 1 goto fail
popd
exit /b 0
:fail
echo Unable to start. Check Python 3.10+ and tkinter.
pause
exit /b 1
