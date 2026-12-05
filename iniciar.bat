@echo off
cd /d "%~dp0"
python -m pip install -q pygame-ce
python dualsense_midi.py
pause
