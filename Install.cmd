@echo off
where py >nul 2>nul
if errorlevel 1 (
  echo Install Python 3.15 x64 with Tk support from python.org, then try again.
  pause
  exit /b 1
)
py -3.15 -E -s -B "%~dp0installer\setup.py" %*
set "SETUP_RESULT=%ERRORLEVEL%"
if not "%SETUP_RESULT%"=="0" pause
exit /b %SETUP_RESULT%
