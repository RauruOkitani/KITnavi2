"""Gmail API で自分あてにメールを送る。標準ライブラリだけで動く。

資格情報マネージャーに置くもの。どれもファイルとログには出さない。
  KitNaviGmailClient  Google Cloud で作ったデスクトップアプリの client_id と client_secret
  KitNaviGmailToken   一度だけブラウザで許可したときにもらう更新用の鍵
  KitNaviMailTo       宛先のアドレス

権限は gmail.send だけ。受信箱は読めない。
学内Wi-Fiでは直接つながらないので、Discord と同じく Windows のプロキシ設定を通して送り直す。
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets as pysecrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import discord_notify  # プロキシの見つけ方を共有する
import kitnavi_secrets as secrets

CLIENT_TARGET = "KitNaviGmailClient"
TOKEN_TARGET = "KitNaviGmailToken"
TO_TARGET = "KitNaviMailTo"
SCOPE = "https://www.googleapis.com/auth/gmail.send"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


class GmailError(Exception):
    pass


class GmailAuthError(GmailError):
    """許可が切れたか取り消された。資格情報の保存.cmd でもう一度許可する。"""


def ready() -> bool:
    return all(secrets.exists(t) for t in (CLIENT_TARGET, TOKEN_TARGET, TO_TARGET))


def _request(url: str, *, data: bytes | None = None, headers: dict | None = None, retries: int = 2) -> dict:
    use_proxy = False
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                     headers={"User-Agent": discord_notify.USER_AGENT, **(headers or {})})
        try:
            with discord_notify._opener(use_proxy).open(req, timeout=20) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                err = json.loads(raw)
            except ValueError:
                err = {}
            if e.code >= 500 and attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            what = err.get("error")
            if isinstance(what, dict):
                what = what.get("status") or what.get("message")
            if what == "invalid_grant" or e.code == 401:
                raise GmailAuthError(f"Gmail の許可が切れています ({what or e.code})") from e
            raise GmailError(f"Google がエラーを返しました ({e.code} {what or ''})".rstrip()) from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if not use_proxy and discord_notify.system_proxy():
                use_proxy = True  # 学内などで直接つながらなければ、プロキシを通して送り直す
                continue
            if attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            raise GmailError(f"Google に接続できません: {getattr(e, 'reason', e)}") from e
    raise GmailError("Google に接続できません")


def _client() -> tuple[str, str]:
    c = secrets.read(CLIENT_TARGET)
    if not c:
        raise GmailError("Gmail のアプリの情報がまだ保存されていません")
    return c[0], c[1]


def _access_token() -> str:
    cid, csec = _client()
    t = secrets.read(TOKEN_TARGET)
    if not t:
        raise GmailAuthError("Gmail の許可がまだです")
    body = urllib.parse.urlencode({"client_id": cid, "client_secret": csec, "refresh_token": t[1],
                                   "grant_type": "refresh_token"}).encode()
    r = _request(TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    return r["access_token"]


def send(subject: str, text: str, html_body: str | None = None) -> str:
    """宛先に1通送る。送ったメールの id を返す。"""
    to = secrets.read(TO_TARGET)
    if not to:
        raise GmailError("メールの宛先がまだ保存されていません")
    msg = EmailMessage()
    msg["To"] = to[1]
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="kitnavi.local")
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    token = _access_token()
    r = _request(SEND_URL, data=json.dumps({"raw": raw}).encode(),
                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return r.get("id", "")


# ---------------------------------------------------------------- 一度だけの許可

def save_client(path: str) -> None:
    """Google Cloud からダウンロードした client_secret_*.json を読み、資格情報マネージャーに入れる。"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    app = data.get("installed")
    if not app:
        raise GmailError("デスクトップアプリの JSON ではありません。種類が デスクトップアプリ のクライアントを作ってください")
    secrets.write(CLIENT_TARGET, app["client_id"], app["client_secret"])


def authorize(timeout_s: int = 300, log=print) -> None:
    """ブラウザで Google の許可画面を開き、許可されたら更新用の鍵を保存する。"""
    cid, csec = _client()
    verifier = pysecrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = pysecrets.token_urlsafe(16)
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state and ("code" in q or "error" in q):
                got.update({k: v[0] for k, v in q.items()})
                text = "許可を受け取りました。この画面は閉じてかまいません。" if "code" in q else \
                    "許可されませんでした。この画面を閉じて、もう一度やり直してください。"
            else:
                text = "このページは KitNavi の許可の受け取り用です。"
            body = f"<html><meta charset='utf-8'><body style='font-family:sans-serif'><p>{text}</p></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def log_message(self, *a):
            pass

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = http.server.HTTPServer(("127.0.0.1", port), Handler)
    redirect = f"http://127.0.0.1:{port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        log("ブラウザで Google の許可画面を開きます。送信用の Google アカウントを選び、許可してください。")
        log("確認されていないアプリ と出たら、詳細 → KitNavi に移動 を選びます。作ったのは自分なので大丈夫です。")
        webbrowser.open(url)
        end = time.time() + timeout_s
        while not got and time.time() < end:
            time.sleep(0.5)
    finally:
        srv.shutdown()
    if not got:
        raise GmailError("5分以内に許可されなかったので、やめました")
    if "error" in got:
        raise GmailError(f"許可されませんでした: {got['error']}")
    body = urllib.parse.urlencode({"client_id": cid, "client_secret": csec, "code": got["code"],
                                   "code_verifier": verifier, "grant_type": "authorization_code",
                                   "redirect_uri": redirect}).encode()
    r = _request(TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    if not r.get("refresh_token"):
        raise GmailError("更新用の鍵がもらえませんでした。もう一度やり直してください")
    secrets.write(TOKEN_TARGET, "refresh_token", r["refresh_token"])
