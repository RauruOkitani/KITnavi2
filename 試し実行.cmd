@echo off
chcp 65001 >nul
rem 取得はするが Discord には送らず、送る内容だけを表示する
"%~dp0.venv\Scripts\python.exe" "%~dp0kitnavi_sync.py" --now --dry-run
pause
