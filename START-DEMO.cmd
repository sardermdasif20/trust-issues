@echo off
setlocal DisableDelayedExpansion
if not exist "%~dp0runtime\windows-x64\python.exe" goto missing
if not exist "%~dp0trust_issues_start.py" goto missing
if not exist "%~dp0tools\launch.py" goto missing
set "TRUST_DEMO_OPTION="
if "%~1"=="" set "TRUST_DEMO_OPTION=--choose-mode"
"%~dp0runtime\windows-x64\python.exe" "%~dp0trust_issues_start.py" demo %TRUST_DEMO_OPTION% %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
:missing
echo Extract the complete Windows x64 ZIP into a new folder before running this launcher.
pause
exit /b 1
