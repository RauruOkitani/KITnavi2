@echo off
chcp 65001 >nul
rem KITナビの窓を前に出す。サインインすると、そのまま取得と通知を行う
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0kitnavi_sync.py" --signin
