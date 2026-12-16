"""KITナビへの自動サインイン。資格情報マネージャーの KitNaviPortal を使う。

手順は kit-portal-mcp の portal._login と同じ。ログイン画面の uid と pw に入れて #StudentLoginBtn を押す。
ボタンの処理が後から付くので、送信されたことを確かめ、されていなければ押し直す。
送信されていない押し直しは、パスワード間違いの回数に数えられない。

送信したあとに失敗したときだけ BAD_PASSWORD を返す。呼ぶ側はそこで自動サインインを止める。
ユーザ名とパスワードは、ログにも画面の保存にも出さない。
"""
from __future__ import annotations

import kitnavi_scrape as ks
import kitnavi_secrets as secrets

OK = "ok"
NO_CREDENTIAL = "no_credential"
BAD_PASSWORD = "bad_password"
LAYOUT = "layout"  # 画面が思っていたのと違う。パスワードは送っていないか、通ったかのどちらか

FORM = 'form[name="loginform"]'


def signin(page, log=print) -> tuple[str, str]:
    """(結果, 説明) を返す。"""
    from playwright.sync_api import TimeoutError as PWTimeout

    cred = secrets.read(secrets.KIT_TARGET)
    if not cred or not cred[0] or not cred[1]:
        return NO_CREDENTIAL, "KITナビの資格情報が保存されていない"
    user, pw = cred

    page.goto(ks.PORTAL_URL, wait_until="load")
    if ks.is_signed_in(page):
        return OK, "すでにサインインしていた"
    try:
        page.wait_for_selector(f'{FORM} input[name="uid"]', timeout=20000)
    except PWTimeout:
        return LAYOUT, "ログイン画面の入力欄が見つからない"
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
    except PWTimeout:
        pass

    sent = False
    for attempt in range(4):
        page.fill(f'{FORM} input[name="uid"]', user)
        page.fill(f'{FORM} input[name="pw"]', pw)
        try:
            with page.expect_request(lambda r: r.method == "POST" and "Login" in r.url, timeout=6000):
                page.click("#StudentLoginBtn")
            sent = True
            break
        except PWTimeout:
            log(f"ログインボタンがまだ反応しないので押し直す {attempt + 1}回目")
            page.wait_for_timeout(2000)
    if not sent:
        _clear_password(page)
        return LAYOUT, "ログインボタンを押しても送信されなかった"

    try:
        page.wait_for_function(
            "() => !document.querySelector('form[name=\"loginform\"]')"
            " && (!!document.querySelector('#KITPC0200')"
            " || !!document.querySelector(\"a[href='javascript:document.headerKitNaviForm.submit()']\"))",
            timeout=30000)
    except PWTimeout:
        if page.locator(f'{FORM} input[name="pw"]').count() > 0:
            _clear_password(page)
            return BAD_PASSWORD, "ユーザ名かパスワードが通らなかった"
        return LAYOUT, "ログイン後の画面が思っていたのと違う"
    page.wait_for_timeout(1500)
    if not ks.is_signed_in(page):
        return LAYOUT, "ログインは通ったがポータルの画面が確かめられない"
    return OK, "自動でサインインした"


def _clear_password(page) -> None:
    try:
        page.evaluate("() => document.querySelectorAll('input[type=password], input[name=pw]')"
                      ".forEach(e => { e.value = ''; })")
    except Exception:
        pass
