@echo off
echo ÇëÎð¹Ø±Õ¡£¡£¡£
set PYTHONHOME=D:\project\python3
set PYTHONPATH=%PYTHONPATH%;%PYTHONHOME%\Script;%PYTHONHOME%
set PATH=%PYTHONHOME%;%PATH%

python tools\sop_web.py -stop
pause