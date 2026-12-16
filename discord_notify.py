"""Discord の Webhook で知らせる。標準ライブラリだけで動く。

Webhook URL は資格情報マネージャーの KitNaviDiscordWebhook から読む。ログには出さない。
1通は2000字まで。長いときは行の切れ目で分けて送る。
送りすぎて 429 が返ったら、Discord が返す待ち時間だけ待って送り直す。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

import kitnavi_secrets as secrets

MAX_LEN = 2000
USER_AGENT = "KitNaviNotifier (local script, 1.0)"


class DiscordError(Exception):
    pass


def split_message(text: str, limit: int = MAX_LEN) -> list[str]:
    """行の切れ目で limit 字以内に分ける。1行が長すぎるときだけ途中で切る。"""
    parts: list[str] = []
    cur = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:limit])
            line = line[limit:]
        add = line if not cur else "\n" + line
        if len(cur) + len(add) > limit:
            parts.append(cur)
            cur = line
        else:
            cur += add
    if cur:
        parts.append(cur)
    return parts or [""]


def webhook_url() -> str | None:
    cred = secrets.read(secrets.DISCORD_TARGET)
    return cred[1] if cred else None


_proxy_cache: list = []


def system_proxy(target: str = "https://discord.com/") -> str | None:
    """Windows のプロキシ設定で target に使うプロキシ。自動検出も含む。直接なら None。

    学内Wi-Fiでは直接の HTTPS が通らず、自動検出のプロキシを通す必要がある。
    Python の urllib は自動検出を読まないので、.NET に聞く。
    """
    if _proxy_cache:
        return _proxy_cache[0]
    import subprocess
    ps = ("$u=[Uri]'" + target + "'; $p=[System.Net.WebRequest]::GetSystemWebProxy().GetProxy($u); "
          "if ($p.Host -ne $u.Host) { $p.AbsoluteUri }")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        px = r.stdout.strip() or None
    except Exception:
        px = None
    _proxy_cache.append(px)
    return px


def _opener(use_proxy: bool):
    if not use_proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    px = system_proxy()
    return urllib.request.build_opener(urllib.request.ProxyHandler({"http": px, "https": px} if px else {}))


def _post(url: str, body: dict, retries: int = 3) -> None:
    data = json.dumps(body).encode("utf-8")
    use_proxy = False
    for attempt in range(retries + 1):
        req = urllib.request.Request(url + ("&" if "?" in url else "?") + "wait=true", data=data, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            with _opener(use_proxy).open(req, timeout=10) as r:
                r.read()
                return
        except urllib.error.HTTPError as e:
            raw = e.read()
            if e.code == 429 and attempt < retries:
                try:
                    wait = float(json.loads(raw).get("retry_after", 2))
                except ValueError:
                    wait = 2.0
                time.sleep(min(wait, 60) + 0.5)
                continue
            if e.code >= 500 and attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            if e.code in (401, 404):
                raise DiscordError(f"Webhook が無効です ({e.code})。作り直して保存し直してください") from e
            raise DiscordError(f"Discord がエラーを返しました ({e.code})") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if not use_proxy and system_proxy():
                use_proxy = True  # 直接つながらなければ、学内などのプロキシを通して送り直す
                continue
            if attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            raise DiscordError(f"Discord に接続できません: {getattr(e, 'reason', e)}") from e


def send(text: str, *, mention_user_id: str | None = None) -> None:
    """text を送る。mention_user_id があれば最初の1通で自分宛てにメンションし、スマホに通知を出す。

    Webhook URL が保存されていなければ DiscordError。
    """
    url = webhook_url()
    if not url:
        raise DiscordError("Discord の Webhook URL がまだ保存されていません")
    prefix = f"<@{mention_user_id}>\n" if mention_user_id else ""
    chunks = split_message(text, MAX_LEN - len(prefix))
    for i, chunk in enumerate(chunks):
        body: dict = {"content": (prefix if i == 0 else "") + chunk,
                      "allowed_mentions": {"users": [mention_user_id] if (mention_user_id and i == 0) else []}}
        _post(url, body)
        if i + 1 < len(chunks):
            time.sleep(1)


if __name__ == "__main__":
    import sys
    send(" ".join(sys.argv[1:]) or "KitNavi から Discord へのテストです")
    print("送りました")
