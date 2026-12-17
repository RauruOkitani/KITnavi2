"""KITナビの未提出課題と時間割を集めて Discord に知らせる。タスク KIT-Navi-Sync と 手動実行.cmd から動く。

  pythonw kitnavi_sync.py            タスクからの実行。前回から3時間以内なら何もしない
  pythonw kitnavi_sync.py --now      今すぐ実行する
  pythonw kitnavi_sync.py --signin   KITナビの窓を前に出してサインインを待ち、続けて実行する
  python  kitnavi_sync.py --dry-run  取得はするが Discord には送らず、送る内容をログに出すだけ
  pythonw kitnavi_sync.py --evening  夜の確認。今日まだ一度も取れていなければ Discord で知らせるだけ

流れ
  1. ポータルに届くか確かめる。VPN がつながるまで少し待ち、届かなければ何もせず終わる
     前回から3時間以内なら何もしない。ただし今日まだ一度も取れていなければ30分あけて試す
  2. 専用プロファイルの Edge 窓でポータルを開く
     サインインしていなければ、資格情報マネージャーの KitNaviPortal で自動でサインインする
     送信したのに通らなかったら、自動サインインを止めて Discord で知らせ、手でのサインインを待つ
  3. kitnavi_scrape.collect で取得し、最新の結果.md と result.json に書く。KitNavi MCP はこれを読む
  4. 毎回 Discord に知らせる。その日初めて取れたら一覧、2回目からは3日以内の締切と前回からの変化
     どちらも最後に、comment_ai.py が Ollama で作った一言を付ける
  5. サインインを保つため、窓は閉じずに最小化して待つ。次のタスクの実行はこの窓に頼む
     窓を閉じれば終わる。keep_window_hours たっても終わる
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import msvcrt
import os
import re
import socket
import sys
import time
import traceback
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import kitnavi_scrape as ks  # noqa: E402
from notify import toast  # noqa: E402

PROFILE = os.path.join(HERE, "profile")
CONFIG = os.path.join(HERE, "config.json")
STATE = os.path.join(HERE, "state.json")
LOG = os.path.join(HERE, "log.txt")
LOCK = os.path.join(HERE, "run.lock")
REQUEST = os.path.join(HERE, "request.json")
RESULT_JSON = os.path.join(HERE, "result.json")
RESULT_MD = os.path.join(HERE, "最新の結果.md")
PORTAL_HOST = "navi.mars.kanazawa-it.ac.jp"

DEFAULT_CONFIG = {
    "min_interval_hours": 3,
    "reach_wait_seconds": 180,
    "signin_wait_minutes": 20,
    "keep_window_hours": 12,
    "refresh_days": 7,
    "estimate_subjects": ["プロジェクトデザイン実践"],
    "auto_signin": True,
    "discord_user_id": "",
    "retry_minutes_until_first_success": 30,
    "evening_hour": 21,
    "comment": True,
    "comment_model": "gemma3:4b",
    "remind": True,  # 締切の前に知らせるか。kitnavi_remind.py が読む
    "remind_minutes": 60,  # 締切の何分前から知らせるか
}


# ---------------------------------------------------------------- 小物

def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 2_000_000:
            os.replace(LOG, os.path.join(HERE, "log.old.txt"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if sys.stdout:
        try:
            print(line, flush=True)
        except Exception:
            pass


def load_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_config() -> dict:
    cfg = load_json(CONFIG, None)
    if cfg is None:
        save_json(CONFIG, DEFAULT_CONFIG)
        cfg = {}
    return {**DEFAULT_CONFIG, **cfg}


def hours_since(iso: str | None) -> float:
    if not iso:
        return 1e9
    return (dt.datetime.now() - dt.datetime.fromisoformat(iso)).total_seconds() / 3600


def today() -> str:
    return dt.date.today().isoformat()


def succeeded_today(state: dict) -> bool:
    return (state.get("last_success_at") or "")[:10] == today()


def is_due(state: dict, cfg: dict) -> bool:
    """前回から min_interval_hours たったか。今日まだ一度も取れていなければ短い間隔で試す。"""
    since = hours_since(state.get("last_run_at"))
    if since >= cfg["min_interval_hours"]:
        return True
    return not succeeded_today(state) and since * 60 >= cfg["retry_minutes_until_first_success"]


def set_problem(text: str) -> None:
    state = load_json(STATE, {})
    state["last_problem"] = f"{dt.datetime.now():%H:%M} {text}"
    save_json(STATE, state)


def discord(text: str, cfg: dict, *, mention: bool = True) -> bool:
    """Discord に送る。失敗してもログに残すだけで止まらない。"""
    try:
        import discord_notify
        discord_notify.send(text, mention_user_id=(cfg.get("discord_user_id") or None) if mention else None)
        return True
    except Exception as e:
        log(f"Discord に送れなかった: {type(e).__name__} {e}")
        return False


def reachable(wait_seconds: int) -> bool:
    end = time.time() + wait_seconds
    while True:
        try:
            with socket.create_connection((PORTAL_HOST, 443), timeout=5):
                return True
        except OSError:
            pass
        if time.time() >= end:
            return False
        time.sleep(10)


def take_lock():
    f = open(LOCK, "a+")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f
    except OSError:
        f.close()
        return None


def set_window(page, state: str) -> None:
    """Edge の窓を minimized / normal にする。"""
    try:
        s = page.context.new_cdp_session(page)
        wid = s.send("Browser.getWindowForTarget")["windowId"]
        s.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": state}})
        s.detach()
        if state == "normal":
            page.bring_to_front()
    except Exception as e:
        log(f"窓の表示を変えられなかった: {e}")


def md_date(s: str | None) -> str:
    if not s:
        return "?"
    d = dt.datetime.strptime(s, "%Y-%m-%d %H:%M")
    return f"{d.month}/{d.day}({'月火水木金土日'[d.weekday()]}) {d:%H:%M}"


# ---------------------------------------------------------------- 結果

def write_result(result: dict) -> None:
    save_json(RESULT_JSON, result)
    t = result["tasks"]
    out = [f"# KITナビの未提出課題 {result['fetched_at']} 時点", ""]
    out += [f"## 未提出の課題 {len(t)} 件 締切の近い順", "",
            "| 締切 | 科目 | 課題 | 提出期間 | 締切の出どころ | 課題のページ |", "|---|---|---|---|---|---|"]
    for x in t:
        mark = " 期限切れ" if x["overdue"] else ""
        out.append(f"| {md_date(x['deadline'])}{mark} | {x['subject']} | {x['title']} | "
                   f"{md_date(x['start'])} 〜 {md_date(x['system_end'])} | {x['source']} | {x['url'] or ''} |")
    out += ["", "## 授業予定 提出物以外", "", "| 日付 | 科目 | 回 | 内容 |", "|---|---|---|---|"]
    for s in result["schedule"]:
        out.append(f"| {s['date']} | {s['subject']} | {s['lecture']} | {s['content']} |")
    out += ["", "## 科目ごとの提出済みの件数", "", "| 科目 | 提出済み |", "|---|---|"]
    for k, v in result["submitted_counts"].items():
        out.append(f"| {k} | {v} |")
    out += ["", "## 開けなかった科目やページ", ""]
    out += [f"- {u['subject']}: {u['reason']}" + (f" {u['checked_at']} の確認" if u.get("checked_at") else "")
            for u in result["unreachable"]] or ["- なし"]
    out += ["", f"このときに開いた講義ページ: {', '.join(result['opened']) or 'なし (前回の内容を使った)'}"]
    with open(RESULT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def short_dt(s: str | None) -> str:
    if not s:
        return "?"
    d = dt.datetime.strptime(s, "%Y-%m-%d %H:%M")
    return f"{d.month}/{d.day} {'月火水木金土日'[d.weekday()]} {d:%H:%M}"


def task_key(x: dict) -> str:
    return str(x.get("ikey") or x.get("key") or f"{x['subject']}|{x['title']}")


INDENT = "　　"  # 全角の空白。Discord でも消えずに字下げになる


def short_subject(s: str) -> str:
    """科目名を短くする。生涯学習特別科目は中の名前だけ、ほかは括弧の部分を外す。"""
    s = unicodedata.normalize("NFKC", s or "").strip()
    m = re.fullmatch(r"生涯学習特別科目\s*\((.+)\)", s)
    if m:
        return m.group(1).strip()
    return re.sub(r"\s*\([^)]*\)\s*", "", s).strip() or s


def short_content(c: str, limit: int = 30) -> str:
    """授業予定の説明は最初の区切りまで。長ければ limit 字で切る。"""
    c = (c or "").strip()
    first = re.split(r"[ 　。]", c, maxsplit=1)[0]
    if len(first) >= 4:
        c = first
    return c if len(c) <= limit else c[:limit] + "…"


def task_block(x: dict, when: str, mark: str = "") -> list[str]:
    """1件を2行で。1行目は締切と科目、2行目は字下げして課題名。mark は科目の後ろに付ける。"""
    est = "  締切は推定" if x.get("estimated") else ""
    return [f"`{when}`  **{short_subject(x['subject'])}**{mark}", f"{INDENT}{x['title']}{est}"]


def daily_message(result: dict, now: dt.datetime) -> str:
    """その日最初の一覧。今日まで、明日まで、3日以内の締切と、今日と明日の授業。"""
    t = [x for x in result["tasks"] if not x["overdue"]]
    d0, d1, d3 = now.date(), now.date() + dt.timedelta(days=1), now.date() + dt.timedelta(days=3)

    def day(x):
        return dt.datetime.strptime(x["deadline"], "%Y-%m-%d %H:%M").date() if x["deadline"] else None

    now_s = now.strftime("%Y-%m-%d %H:%M")
    today_t = [x for x in t if day(x) == d0 and x["deadline"] >= now_s]
    tomorrow_t = [x for x in t if day(x) == d1]
    soon_t = [x for x in t if day(x) and d1 < day(x) <= d3]
    out = [f"**KITナビ  {now.month}/{now.day} {'月火水木金土日'[now.weekday()]}**"]
    for title, items, full, mark in (("今日まで", today_t, False, "（未提出）"), ("明日まで", tomorrow_t, False, ""),
                                     ("3日以内", soon_t, True, "")):
        if items:
            if len(out) > 1:
                out.append("")
            out.append(f"**{title}  {len(items)}件**")
            for x in items:
                out += task_block(x, short_dt(x["deadline"]) if full else x["deadline"][11:], mark)
    if not (today_t or tomorrow_t or soon_t):
        out += ["", "3日以内の課題はすべて提出済みです"]
        nxt = next((x for x in t if x["deadline"] and x["deadline"] >= now_s), None)
        if nxt:
            out += ["", "**次の締切**"] + task_block(nxt, short_dt(nxt["deadline"]))
    tt = result.get("timetable") or {}
    if tt:
        for label, day in (("今日の授業", d0), ("明日の授業", d1)):
            out += [""] + timetable_lines(label, tt.get(day.isoformat()) or [],
                                          (result.get("calendar") or {}).get(day.isoformat()))
    else:  # 時間割が読めなかったときは、前からの授業予定を出す
        sched = [s for s in result.get("schedule", []) if s.get("date") in (d0.isoformat(), d1.isoformat())]
        if sched:
            out += ["", "**授業予定**"]
            for s in sched:
                out.append(f"`{'今日' if s['date'] == d0.isoformat() else '明日'}`  **{short_subject(s['subject'])}**")
                out.append(f"{INDENT}{short_content(s['content'])}")
    return "\n".join(out)


# 時限の始まり。2026-12-16 にユーザーが確認済み
PERIOD_START = {1: "8:40", 2: "10:35", 3: "13:15", 4: "15:10", 5: "17:05"}


def lecture_text(e: dict, limit: int = 40) -> str:
    """授業明細の内容の1行目。回の番号を前に付ける。"""
    first = next((ln.strip() for ln in (e.get("content") or "").split("\n") if ln.strip()), "")
    first = re.sub(r"^[☆★・●○■◆]+", "", first).strip()
    if len(first) > limit:
        first = first[:limit] + "…"
    head = e.get("lecture") or ""
    return f"{head} {first}".strip() or "授業明細に内容がありません"


def timetable_lines(label: str, items: list[dict], calendar: str | None) -> list[str]:
    out = [f"**{label}**"]
    if calendar:
        out.append(f"{INDENT}{calendar}")
    if not items:
        out.append(f"{INDENT}授業はありません")
        return out
    for e in items:
        p = f"{e['period']}限" if e["last"] == e["period"] else f"{e['period']}-{e['last']}限"
        start = PERIOD_START.get(e["period"], "")
        notes = [n.strip("[]［］") for n in e.get("notes") or []]
        if e.get("mode") and e["mode"] != "対面":
            notes.append(e["mode"])
        room = re.sub(r"\s*から.*?に$", "", e.get("room") or "").strip()  # 教室変更は新しい教室だけ
        if "から" in (e.get("room") or "") and e["room"].endswith("に"):
            room = e["room"].split("から", 1)[1][:-1].strip()
        tail = "  ".join(x for x in (room, *notes) if x)
        out.append(f"`{p} {start}`  **{short_subject(e['subject'])}**" + (f"  {tail}" if tail else ""))
        out.append(f"{INDENT}{lecture_text(e)}")
    return out


def diff_parts(result: dict, known: dict) -> tuple[list, list]:
    """前回から増えた課題と、締切が変わった課題 (前の締切, 課題)。"""
    new, moved = [], []
    for x in result["tasks"]:
        if x["overdue"]:
            continue
        k = task_key(x)
        if k not in known:
            new.append(x)
        elif known[k] != x["deadline"]:
            moved.append((known[k], x))
    return new, moved


def diff_lines(new: list, moved: list) -> list[str]:
    out: list[str] = []
    if new:
        out += ["", f"**新しい課題  {len(new)}件**"]
        for x in new:
            out += task_block(x, short_dt(x["deadline"]))
    if moved:
        out += ["", f"**締切の変更  {len(moved)}件**"]
        for old, x in moved:
            out += task_block(x, f"{short_dt(old)} → {short_dt(x['deadline'])}")
    return out


def diff_message(result: dict, known: dict) -> str | None:
    """前回から増えた課題と締切が変わった課題。無ければ None。"""
    new, moved = diff_parts(result, known)
    if not new and not moved:
        return None
    return "\n".join(["**KITナビ  課題の変更**"] + diff_lines(new, moved))


def soon_tasks(result: dict, now: dt.datetime, days: int = 3) -> list[dict]:
    """今から days 日後の終わりまでに締切がある未提出。"""
    now_s = now.strftime("%Y-%m-%d %H:%M")
    end = (now.date() + dt.timedelta(days=days)).isoformat() + " 23:59"
    return [x for x in result["tasks"] if not x["overdue"] and x["deadline"] and now_s <= x["deadline"] <= end]


def newly_submitted(result: dict, known: dict) -> list[dict]:
    """前回は未提出で、今回は提出済みになった課題。"""
    return [x for x in result.get("submitted", []) if task_key(x) in known]


def run_message(result: dict, known: dict, now: dt.datetime) -> str:
    """2回目からの毎回の知らせ。3日以内の締切の状況と、前回からの変わったところ。"""
    out = [f"**KITナビ  {now.month}/{now.day} {'月火水木金土日'[now.weekday()]} {now:%H:%M}**"]
    soon = soon_tasks(result, now)
    if soon:
        out.append(f"**3日以内の締切  {len(soon)}件**")
        for x in soon:
            same_day = x["deadline"][:10] == now.date().isoformat()
            out += task_block(x, ("今日 " + x["deadline"][11:]) if same_day else short_dt(x["deadline"]),
                              "（未提出）" if same_day else "")
    else:
        out.append("3日以内の課題はすべて提出済みです")
    out += submitted_lines(newly_submitted(result, known))
    out += diff_lines(*diff_parts(result, known))
    return "\n".join(out)


def submitted_lines(done: list[dict]) -> list[str]:
    if not done:
        return []
    out = ["", f"**提出済みになった  {len(done)}件**"]
    for x in done:
        out += [f"**{short_subject(x['subject'])}**", f"{INDENT}{x['title']}"]
    return out


def comment_facts(result: dict, now: dt.datetime, done_count: int) -> dict:
    """一言コメントの材料。課題名や授業内容は入れない。"""
    soon = soon_tasks(result, now)
    today_left = [x for x in soon if x["deadline"][:10] == now.date().isoformat()]
    h = now.hour
    part = "深夜" if h < 5 else "朝" if h < 10 else "昼" if h < 15 else "夕方" if h < 19 else "夜"
    facts = {"曜日": "月火水木金土日"[now.weekday()] + "曜", "時間帯": part,
             "3日以内の未提出": f"{len(soon)}件", "今日が締切の未提出": f"{len(today_left)}件",
             "前回の確認から提出済みになった": f"{done_count}件"}
    if soon:  # 科目名を渡すと小さいモデルはその科目の話ばかりになるので、残り時間だけ渡す
        left = dt.datetime.strptime(soon[0]["deadline"], "%Y-%m-%d %H:%M") - now
        hours = int(left.total_seconds() // 3600)
        facts["一番近い締切まで"] = f"あと{hours}時間" if hours < 48 else f"あと{left.days}日"
    classes = (result.get("timetable") or {}).get(now.date().isoformat())
    if classes is not None:
        facts["今日の授業"] = f"{len(classes)}コマ" if classes else "なし"
    return facts


def add_comment(msg: str, result: dict, cfg: dict, state: dict, now: dt.datetime, done_count: int,
                *, remember: bool) -> str:
    """知らせの最後に一言を付ける。作れなくても知らせは止めない。"""
    if not cfg.get("comment"):
        return msg
    try:
        import comment_ai
        text, src = comment_ai.generate(comment_facts(result, now, done_count), list(state.get("comments") or []),
                                        model=cfg.get("comment_model") or comment_ai.DEFAULT_MODEL, log=log)
        if remember:
            comment_ai.remember(state, text)
        log(f"一言 {src}: {text}")
        return f"{msg}\n\n> {text}"
    except Exception as e:
        log(f"一言を付けられなかった: {type(e).__name__} {e}")
        return msg


def notify_discord(result: dict, cfg: dict, state: dict, *, dry_run: bool = False) -> None:
    """毎回知らせる。その日初めてなら一覧、2回目からは3日以内の締切の状況と前回からの変化。
    どちらも最後に一言を付ける。送れたら state の notify を進める。
    dry_run のときは送らず、送る内容をログに出すだけで、state も進めない。"""
    now = dt.datetime.now()
    prev = state.get("notify") or {}
    known = prev.get("known") or {}
    known_now = {task_key(x): x["deadline"] for x in result["tasks"]}
    done = newly_submitted(result, known)
    if prev.get("date") != today():
        msg = daily_message(result, now) + "\n".join([""] + submitted_lines(done)) if done else \
            daily_message(result, now)
    else:
        msg = run_message(result, known, now)
    msg = add_comment(msg, result, cfg, state, now, len(done), remember=not dry_run)
    if dry_run:
        log("(試し) Discord には送らない。送る内容:\n" + msg)
        return
    if discord(msg, cfg):
        state["notify"] = {"date": today(), "known": known_now}


def notify_result(result: dict) -> None:
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    t = result["tasks"]
    upcoming = [x for x in t if x["deadline"] and x["deadline"] >= now]
    overdue = [x for x in t if x["overdue"]]
    if upcoming:
        x = upcoming[0]
        head = f"未提出 {len(t)}件、一番近い締切は {md_date(x['deadline'])} {x['title']}（{x['subject']}）"
    else:
        head = f"未提出 {len(t)}件"
    lines = []
    if overdue:
        lines.append(f"期限切れ {len(overdue)} 件")
    if result["unreachable"]:
        lines.append(f"開けなかった科目やページ {len(result['unreachable'])} 件")
    toast("KITナビ", head, " ".join(lines))


# ---------------------------------------------------------------- 実行

class Session:
    def __init__(self, ctx, cfg: dict):
        self.ctx, self.cfg = ctx, cfg
        self.portal = ctx.pages[0] if ctx.pages else ctx.new_page()
        for pg in ctx.pages[1:]:  # 前回の残りのタブは閉じる
            pg.close()

    def find_signed_in(self):
        for pg in self.ctx.pages:
            if ks.is_signed_in(pg):
                self.portal = pg
                return True
        return False

    def auto_signin(self) -> bool:
        """資格情報マネージャーの値で自動サインインする。止めてあるときや資格情報が無いときは False。"""
        if not self.cfg["auto_signin"]:
            return False
        state = load_json(STATE, {})
        if state.get("auto_signin_stopped"):
            log(f"自動サインインは {state['auto_signin_stopped']} から止めてある")
            return False
        if not reachable(15):
            log("ポータルに届かないので自動サインインしない")
            return False
        import kitnavi_signin as si
        try:
            res, why = si.signin(self.portal, log=log)
        except Exception as e:
            res, why = si.LAYOUT, f"{type(e).__name__} {e}"
        log(f"自動サインイン: {why}")
        if res == si.OK:
            return True
        if res == si.BAD_PASSWORD:
            state = load_json(STATE, {})
            state["auto_signin_stopped"] = dt.datetime.now().isoformat(timespec="seconds")
            save_json(STATE, state)
            msg = ("KITナビの自動サインインに失敗したので、自動サインインを止めました。\n"
                   "アカウントロックを防ぐため、直すまで自動では試しません。\n"
                   f"パスワードを変えた場合は {os.path.join(HERE, '資格情報の保存.cmd')} で保存し直すと再開します。")
            discord(msg, self.cfg)
            toast("KITナビの自動サインインを止めました", "資格情報の保存.cmd で保存し直すと再開します")
        elif res == si.LAYOUT:
            discord(f"KITナビの自動サインインができませんでした: {why}\n手でのサインインを待ちます。", self.cfg)
        return False

    def wait_signin(self) -> bool:
        if self.find_signed_in():
            return True
        if self.auto_signin() and self.find_signed_in():
            return True
        if "/portal/student" not in self.portal.url:
            self.portal.goto(ks.PORTAL_URL)
        set_window(self.portal, "normal")
        set_problem("サインインを待った")
        toast("KITナビに再サインインしてください", "開いた Edge の窓でサインインすると、続きを自動で進めます")
        log("サインインを待つ")
        end = time.time() + self.cfg["signin_wait_minutes"] * 60
        while time.time() < end:
            if not self.ctx.pages:
                return False
            if self.find_signed_in():
                log("サインインされた")
                self.portal.wait_for_timeout(1500)
                return True
            try:
                self.ctx.pages[0].wait_for_timeout(3000)
            except Exception:
                time.sleep(3)
        log("サインインされなかったので終わる")
        return False

    def run(self, *, dry_run: bool) -> bool:
        """1回分。サインイン待ちで諦めたら False。"""
        state = load_json(STATE, {})
        if not self.find_signed_in():
            state["last_run_at"] = dt.datetime.now().isoformat(timespec="seconds")
            save_json(STATE, state)
            if not self.wait_signin():
                return False
            state = load_json(STATE, {})  # wait_signin が書いた内容を取り込む
        state["last_run_at"] = dt.datetime.now().isoformat(timespec="seconds")
        log("取得を始める")
        for attempt in (1, 2):
            try:
                result = ks.collect(self.ctx, self.portal, state.setdefault("kit_cache", {}),
                                    estimate_subjects=self.cfg["estimate_subjects"],
                                    refresh_days=self.cfg["refresh_days"], log=log)
                break
            except ks.NotSignedIn:
                log("サインインが切れていた")
                save_json(STATE, state)
                if attempt == 2 or not self.wait_signin():
                    return False
                state = load_json(STATE, {})
            except Exception as e:
                log("取得に失敗した: " + "".join(traceback.format_exception_only(e)).strip())
                log(traceback.format_exc())
                ks.close_others(self.ctx, self.portal)
                if attempt == 1:  # 回線が一時的に遅いことがあるので、トップに戻って1回だけやり直す
                    log("ポータルのトップに戻ってもう一度試す")
                    try:
                        self.portal.goto(ks.TOP_URL, wait_until="domcontentloaded")
                        self.portal.wait_for_timeout(2000)
                        continue
                    except Exception:
                        pass
                state["last_problem"] = f"{dt.datetime.now():%H:%M} 取得に失敗した {type(e).__name__}"
                save_json(STATE, state)
                toast("KITナビの取得に失敗しました", f"{LOG} を見てください")
                discord(f"KITナビの取得に失敗しました: {type(e).__name__}\n{LOG} を見てください",
                        self.cfg, mention=False)
                return True
        save_json(STATE, state)
        log(f"未提出 {len(result['tasks'])} 件、授業予定 {len(result['schedule'])} 件、"
            f"開けなかった {len(result['unreachable'])} 件")
        for u in result["unreachable"]:
            log(f"開けなかった: {u['subject']} {u['reason']}")
        state["last_success_at"] = dt.datetime.now().isoformat(timespec="seconds")
        state.pop("last_problem", None)
        save_json(STATE, state)
        write_result(result)
        notify_result(result)
        notify_discord(result, self.cfg, state, dry_run=dry_run)
        save_json(STATE, state)
        log("終わり")
        return True


def serve(args, cfg) -> None:
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, channel="msedge", headless=False, viewport=None)
        try:
            s = Session(ctx, cfg)
            s.portal.goto(ks.PORTAL_URL)
            req = {"now": True, "signin": args.signin, "dry_run": args.dry_run}
            quit_at = time.time() + cfg["keep_window_hours"] * 3600
            while True:
                if req:
                    due = req.get("now") or is_due(load_json(STATE, {}), cfg)
                    if req.get("signin"):
                        set_window(s.portal, "normal")
                    if due:
                        if not s.run(dry_run=bool(req.get("dry_run"))):
                            break
                        set_window(s.portal, "minimized")
                    else:
                        log("前回から間がないので今回は取得しない")
                    req = None
                if not ctx.pages or time.time() > quit_at:
                    log("窓が閉じられたか、待つ時間が過ぎたので終わる")
                    break
                if os.path.exists(REQUEST):
                    req = load_json(REQUEST, {}) or {}
                    try:
                        os.remove(REQUEST)
                    except OSError:
                        pass
                    log("次の実行を頼まれた")
                    if not reachable(15):
                        log("ポータルに届かないので今回は取得しない")
                        req = None
                    continue
                try:
                    ctx.wait_for_event("page", timeout=3000)
                except PWTimeout:
                    pass
                except Exception:
                    break
        finally:
            try:
                ctx.close()
            except Exception:
                pass


def evening_check(cfg: dict) -> None:
    """今日まだ一度も取れていなければ Discord で知らせる。1日1回だけ。"""
    if dt.datetime.now().hour < cfg["evening_hour"]:
        return  # スリープ明けの遅れた実行が翌朝に動いたときは知らせない
    state = load_json(STATE, {})
    if succeeded_today(state):
        log("夜の確認: 今日は取れているので何もしない")
        return
    if state.get("evening_sent") == today():
        return
    why = state.get("last_problem") or "今日はまだ一度もポータルに届いていません"
    last = state.get("last_success_at")
    msg = ("**KITナビ 今日はまだ確認できていません**\n"
           f"最後に取れたのは {short_dt(last[:16].replace('T', ' ')) if last else 'まだ無し'}\n"
           f"今日の様子: {why}\n"
           f"VPN か学内Wi-Fiにつないで {os.path.join(HERE, '手動実行.cmd')} を実行すると確認できます")
    if stopped := state.get("auto_signin_stopped"):
        msg += f"\n自動サインインは {stopped[:16].replace('T', ' ')} から止まっています"
    if discord(msg, cfg):
        state = load_json(STATE, {})
        state["evening_sent"] = today()
        save_json(STATE, state)
        log("夜の確認: 今日まだ取れていないことを Discord で知らせた")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", action="store_true")
    ap.add_argument("--signin", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--evening", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    if args.evening:
        evening_check(cfg)
        return
    force = args.now or args.signin
    lock = take_lock()
    if not lock:
        save_json(REQUEST, {"now": force, "signin": args.signin, "dry_run": args.dry_run})
        log("すでに動いている窓に実行を頼んだ")
        return
    try:
        if os.path.exists(REQUEST):
            os.remove(REQUEST)
        if not force and not is_due(load_json(STATE, {}), cfg):
            log("前回から間がないので何もしない")
            return
        if not reachable(cfg["reach_wait_seconds"] if not force else 15):
            log("ポータルに届かないので何もしない (VPN につながっていない)")
            set_problem("ポータルに届かなかった。VPN も学内Wi-Fiもつながっていない")
            if force:
                toast("KITナビに届きません", "大学VPN につながっているか確かめてください")
            return
        serve(args, cfg)
    except Exception:
        log("止まった: " + traceback.format_exc())
    finally:
        lock.close()


if __name__ == "__main__":
    main()
