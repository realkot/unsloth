@echo off
"%USERPROFILE%\.unsloth\studio\unsloth_studio\Scripts\python.exe" -B "%~dp0unsloth\tools\live-cpu\reapply.py" %*
if errorlevel 1 (echo Failed. Check the message above. & pause & exit /b 1)
echo Done.
