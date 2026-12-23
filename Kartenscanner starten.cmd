@echo off
rem Startet den Kartenscanner im eigenen Fenster (ohne Konsolenfenster)
cd /d "%~dp0app"
start "" "%~dp0.venv\Scripts\pythonw.exe" main.py
