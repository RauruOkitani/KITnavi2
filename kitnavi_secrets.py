"""資格情報マネージャーへの保存と読み出し。値はファイルにもログにも出さない。

  python kitnavi_secrets.py kit        KITナビのユーザ名とパスワードを保存する
  python kitnavi_secrets.py discord    Discord の Webhook URL を保存する
  python kitnavi_secrets.py status     保存されているかどうかだけを表示する
  python kitnavi_secrets.py remove-kit / remove-discord   削除する

保存先は資格情報マネージャーの Windows 資格情報、汎用資格情報です。
VPN スクリプトの KitVpnAutoConnect と同じ方式で、このPCのこのユーザだけが読めます。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import getpass
import sys

KIT_TARGET = "KitNaviPortal"
DISCORD_TARGET = "KitNaviDiscordWebhook"

CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
ERROR_NOT_FOUND = 1168


class CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wt.DWORD),
        ("Type", wt.DWORD),
        ("TargetName", wt.LPWSTR),
        ("Comment", wt.LPWSTR),
        ("LastWritten", wt.FILETIME),
        ("CredentialBlobSize", wt.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wt.DWORD),
        ("AttributeCount", wt.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wt.LPWSTR),
        ("UserName", wt.LPWSTR),
    ]


_adv = ctypes.WinDLL("advapi32", use_last_error=True)
_adv.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
_adv.CredReadW.restype = wt.BOOL
_adv.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wt.DWORD]
_adv.CredWriteW.restype = wt.BOOL
_adv.CredDeleteW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD]
_adv.CredDeleteW.restype = wt.BOOL
_adv.CredFree.argtypes = [ctypes.c_void_p]


def read(target: str) -> tuple[str, str] | None:
    """(ユーザ名, 秘密の値) を返す。無ければ None。"""
    p = ctypes.POINTER(CREDENTIAL)()
    if not _adv.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(p)):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return None
        raise OSError(err, f"資格情報 {target} を読めませんでした")
    try:
        c = p.contents
        blob = ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)
        return (c.UserName or "", blob.decode("utf-16-le"))
    finally:
        _adv.CredFree(p)


def write(target: str, user: str, secret: str) -> None:
    data = secret.encode("utf-16-le")
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    c = CREDENTIAL()
    c.Type = CRED_TYPE_GENERIC
    c.TargetName = target
    c.CredentialBlobSize = len(data)
    c.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
    c.Persist = CRED_PERSIST_LOCAL_MACHINE
    c.UserName = user
    if not _adv.CredWriteW(ctypes.byref(c), 0):
        raise OSError(ctypes.get_last_error(), f"資格情報 {target} を保存できませんでした")


def remove(target: str) -> bool:
    if _adv.CredDeleteW(target, CRED_TYPE_GENERIC, 0):
        return True
    if ctypes.get_last_error() == ERROR_NOT_FOUND:
        return False
    raise OSError(ctypes.get_last_error(), f"資格情報 {target} を削除できませんでした")


def exists(target: str) -> bool:
    try:
        return read(target) is not None
    except OSError:
        return False


# ---------------------------------------------------------------- 保存の画面

def _save_kit() -> None:
    print("KITナビにサインインするユーザ名とパスワードを保存します。")
    print("パスワードは入力しても画面に表示されません。\n")
    user = input("ユーザ名: ").strip()
    pw = getpass.getpass("パスワード: ")
    pw2 = getpass.getpass("もう一度パスワード: ")
    if not user or not pw:
        sys.exit("空なので保存しませんでした。")
    if pw != pw2:
        sys.exit("2回のパスワードが違うので保存しませんでした。")
    write(KIT_TARGET, user, pw)
    print(f"\n保存しました。資格情報マネージャーの {KIT_TARGET} に入っています。")
    _clear_stop()


def _clear_stop() -> None:
    """自動サインインを止めていたら解除する。"""
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return
    if state.pop("auto_signin_stopped", None):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        print("止めていた自動サインインを再開します。")


def _save_discord() -> None:
    print("Discord の Webhook URL を保存します。")
    print("チャンネルの設定 → 連携サービス → ウェブフック で作り、URL をコピーして貼り付けてください。")
    print("入力しても画面に表示されません。\n")
    url = getpass.getpass("Webhook URL: ").strip()
    if not url.startswith(("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")):
        sys.exit("Discord の Webhook URL ではないようなので保存しませんでした。")
    write(DISCORD_TARGET, "webhook", url)
    print(f"\n保存しました。資格情報マネージャーの {DISCORD_TARGET} に入っています。")


def _status() -> None:
    for name, t in (("KITナビ", KIT_TARGET), ("Discord", DISCORD_TARGET)):
        print(f"{name}: {'保存済み' if exists(t) else 'まだ'}  {t}")


def _set_user_id() -> None:
    import json
    import os
    print("Discord で自分宛てにメンションすると、スマホに通知が届きます。")
    print("Discord の設定 → 詳細設定 → 開発者モード をオンにし、自分のアイコンを右クリック → ユーザーIDをコピー で取れます。")
    print("空のまま Enter でメンションなしにします。\n")
    uid = input("ユーザーID: ").strip()
    if uid and not uid.isdigit():
        sys.exit("数字だけのIDではないので保存しませんでした。")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["discord_user_id"] = uid
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    print("保存しました。" if uid else "メンションなしにしました。")


def _test_discord() -> None:
    import json
    import os
    import discord_notify
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    try:
        with open(path, encoding="utf-8") as f:
            uid = json.load(f).get("discord_user_id") or None
    except (OSError, ValueError):
        uid = None
    discord_notify.send("KitNavi から Discord へのテストです。これが届けば通知の準備はできています。", mention_user_id=uid)
    print("送りました。Discord を見てください。")


def _menu() -> None:
    actions = {"1": _save_kit, "2": _save_discord, "3": _set_user_id, "4": _test_discord}
    while True:
        print("=" * 50)
        _status()
        print()
        print("やりたいことの番号を1つ入れて Enter を押してください。")
        print("ユーザ名やパスワードは、番号を選んだあとに聞きます。\n")
        print("  1  KITナビのユーザ名とパスワードを保存する")
        print("  2  Discord の Webhook URL を保存する")
        print("  3  Discord の自分のユーザーIDを設定する  メンション用、なくてもよい")
        print("  4  Discord にテストを送る")
        print("  何も入れずに Enter で終わる")
        choice = input("\n番号 1から4: ").strip()
        print()
        if not choice:
            return
        if choice not in actions:
            print("1から4の番号だけを入れてください。ほかの文字は使わず、保存もしていません。\n")
            continue
        try:
            actions[choice]()
        except SystemExit as e:  # 入力の誤りで止めたときもメニューに戻る
            if e.code not in (None, 0):
                print(e.code)
        except Exception as e:
            print(f"うまくいきませんでした: {type(e).__name__} {e}")
        print()


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "menu":
        _menu()
    elif cmd == "kit":
        _save_kit()
    elif cmd == "discord":
        _save_discord()
    elif cmd == "remove-kit":
        print("削除しました" if remove(KIT_TARGET) else "保存されていませんでした")
    elif cmd == "remove-discord":
        print("削除しました" if remove(DISCORD_TARGET) else "保存されていませんでした")
    else:
        _status()


if __name__ == "__main__":
    main()
