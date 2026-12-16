@echo off
chcp 65001 >nul
rem KITナビの取得と Discord への通知を今すぐ行う。前回から3時間以内でも実行する
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0kitnavi_sync.py" --now
