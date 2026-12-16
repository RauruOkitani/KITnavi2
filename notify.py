"""Windows の通知 (トースト) を出す。PowerShell の WinRT を使うので追加の部品は要らない。"""
from __future__ import annotations

import base64
import subprocess
from xml.sax.saxutils import escape

# Windows PowerShell の AppUserModelID。登録なしで通知を出せる
_AUMID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"

_PS = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime] | Out-Null
$d = New-Object Windows.Data.Xml.Dom.XmlDocument
$d.LoadXml([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{xml}')))
$n = [Windows.UI.Notifications.ToastNotification]::new($d)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{aumid}').Show($n)
"""


def toast(title: str, *lines: str) -> bool:
    texts = "".join(f"<text>{escape(t)}</text>" for t in (title, *lines) if t)
    xml = f'<toast><visual><binding template="ToastGeneric">{texts}</binding></visual></toast>'
    script = _PS.replace("{xml}", base64.b64encode(xml.encode("utf-8")).decode()).replace("{aumid}", _AUMID)
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-EncodedCommand", enc], capture_output=True, timeout=60,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


if __name__ == "__main__":
    import sys
    print(toast(*(sys.argv[1:] or ["KITナビ取り込み", "通知のテストです"])))
