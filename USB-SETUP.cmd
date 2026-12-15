@echo off
setlocal DisableDelayedExpansion
if not exist "%~dp0runtime\windows-x64\python.exe" goto missing
if not exist "%~dp0trust_issues_start.py" goto missing
if not exist "%~dp0tools\board.py" goto missing
"%~dp0runtime\windows-x64\python.exe" "%~dp0trust_issues_start.py" setup %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
:missing
echo Extract the complete Windows x64 ZIP into a new folder before running this launcher.
pause
exit /b 1
