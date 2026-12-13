@echo off

call "%~dp0app\Launch-Setup.cmd" %*

exit /b %errorlevel%

