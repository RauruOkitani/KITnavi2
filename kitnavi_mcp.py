"""KitNavi の MCP サーバー (標準入出力)。KitNavi が取った課題と時間割を Claude から読む。

  python kitnavi_mcp.py      Claude には claude mcp add で登録する

道具
  list_tasks   未提出の課題と締切。期間や科目で絞れる。提出済みや期限切れも見られる
  timetable    今日から7日分の時間割。時限、教室、教室変更、授業明細のその日の内容
  lectures     科目ごとの授業明細。各回の日付と内容
  fetch_now    KITナビを今すぐ読み直す。前回の取得から10分以内なら読み直さない

読むのは result.json、state.json、log.txt だけで、どれにも書かない。KITナビを開くのは fetch_now の
ときだけで、そのときも kitnavi_sync.py --now に任せる。KITナビでは見るだけ。標準ライブラリだけで動く。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import socket
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import kitnavi_scrape as ks  # noqa: E402  どちらも playwright は読み込まない
import kitnavi_sync as kn  # noqa: E402

FETCH_MIN_INTERVAL_MIN = 10   # これより短い間隔では KITナビを読み直さない
FETCH_WAIT_SECONDS = 180      # 取得の終わりを待つ長さ
STALE_HOURS = 6               # これより古い結果には注意を付ける
WEEK = "月火水木金土日"

TOOLS = [
    {"name": "list_tasks",
     "description": "KITナビの未提出の課題を締切の近い順に返す。答えるときは先頭の取得時刻も伝えること。"
                    "締切が推定のものには、締切は推定 と付いている。",
     "inputSchema": {"type": "object", "properties": {
         "within_days": {"type": "integer", "description": "今日から何日以内の締切か。0 で今日まで。省くと全部"},
         "subject": {"type": "string", "description": "科目名の一部。省くと全部の科目"},
         "include_overdue": {"type": "boolean", "description": "期限切れの未提出も含める。既定は false"},
         "include_submitted": {"type": "boolean", "description": "提出済みの課題も返す。既定は false"}}}},
    {"name": "timetable",
     "description": "ポータルの時間割と授業明細から、日ごとの授業を返す。時限と開始時刻、科目、教室、教室変更、"
                    "その日の回と内容。取得した日から7日分だけある。",
     "inputSchema": {"type": "object", "properties": {
         "date": {"type": "string", "description": "YYYY-MM-DD か today か tomorrow。省くと今日"},
         "days": {"type": "integer", "description": "何日分か。1から7。既定は1"}}}},
    {"name": "lectures",
     "description": "科目の授業明細。各回の日付、対面かどうか、内容、授業の方法。次の授業の内容を調べるときに使う。",
     "inputSchema": {"type": "object", "required": ["subject"], "properties": {
         "subject": {"type": "string", "description": "科目名の一部"},
         "upcoming_only": {"type": "boolean", "description": "今日以降の回だけ。既定は true"}}}},
    {"name": "fetch_now",
     "description": "KITナビを今すぐ読み直して、結果を新しくする。VPN か学内Wi-Fiにつながっているときだけ動く。"
                    "1分ほどかかる。前回の取得から10分以内なら読み直さずに今の結果を使う。"
                    "終わったら list_tasks や timetable で中身を読む。",
     "inputSchema": {"type": "object", "properties": {}}},
]


# ---------------------------------------------------------------- 読む

def load() -> tuple[dict, dict]:
    return kn.load_json(kn.RESULT_JSON, {}), kn.load_json(kn.STATE, {})


def wday(d: dt.date) -> str:
    return f"{d.month}/{d.day} {WEEK[d.weekday()]}"


def header(result: dict, state: dict) -> list[str]:
    """取得時刻と、気をつけること。"""
    at = result.get("fetched_at")
    if not at:
        return ["まだ一度も取得できていません。fetch_now を試してください"]
    age = (dt.datetime.now() - dt.datetime.strptime(at, "%Y-%m-%d %H:%M")).total_seconds() / 3600
    ago = f"{max(0, int(age * 60))}分前" if age < 1 else f"{age:.1f}時間前"
    out = [f"取得時刻 {at} {ago}"]
    if age >= STALE_HOURS:
        out.append(f"注意: {STALE_HOURS}時間以上前の情報です。VPN か学内Wi-Fiにつないで fetch_now で新しくできます")
    if state.get("last_problem"):
        out.append(f"直近の取得の問題: {state['last_problem']}")
    if state.get("auto_signin_stopped"):
        out.append("注意: 自動サインインが止まっています。資格情報の保存.cmd で保存し直すと再開します")
    return out


def task_line(x: dict, *, end_key: str = "deadline") -> str:
    when = kn.short_dt(x.get(end_key)) if x.get(end_key) else "締切不明"
    tags = [t for t, on in (("締切は推定", x.get("estimated")), ("期限切れ", x.get("overdue"))) if on]
    if x.get("kind"):
        tags.append(x["kind"])
    tail = "  " + "、".join(tags) if tags else ""
    return f"- {when}  {kn.short_subject(x['subject'])}  {x['title']}{tail}"


def list_tasks(a: dict) -> str:
    result, state = load()
    out = header(result, state)
    now = dt.datetime.now()
    now_s = now.strftime("%Y-%m-%d %H:%M")
    sub = ks.norm(a.get("subject"))
    tasks = [x for x in result.get("tasks", []) if not sub or sub in ks.norm(x["subject"])]
    if not a.get("include_overdue"):
        tasks = [x for x in tasks if not x["overdue"] and (not x["deadline"] or x["deadline"] >= now_s)]
    if a.get("within_days") is not None:
        limit = (now.date() + dt.timedelta(days=int(a["within_days"]))).isoformat() + " 23:59"
        tasks = [x for x in tasks if x["deadline"] and x["deadline"] <= limit]
    out += ["", f"未提出 {len(tasks)}件 締切の近い順"]
    out += [task_line(x) for x in tasks] or ["- なし"]
    if a.get("include_submitted"):
        done = [x for x in result.get("submitted", []) if not sub or sub in ks.norm(x["subject"])]
        done.sort(key=lambda x: x.get("end") or "", reverse=True)
        out += ["", f"提出済み {len(done)}件 締切の新しい順"]
        out += [task_line(x, end_key="end") for x in done] or ["- なし"]
    if result.get("unreachable"):
        out += ["", "講義ページを開けなかった科目: " + "、".join(u["subject"] for u in result["unreachable"])
                + "。この科目は課題状況照会の情報だけで、締切が正確でないことがある"]
    return "\n".join(out)


def parse_day(s: str | None) -> dt.date:
    s = (s or "today").strip().lower()
    today = dt.date.today()
    if s in ("today", "今日"):
        return today
    if s in ("tomorrow", "明日"):
        return today + dt.timedelta(days=1)
    return dt.date.fromisoformat(s)


def room_text(room: str) -> str:
    """教室変更は 元の教室から新しい教室に の形で来るので、新しい教室を先にする。"""
    if "から" in room and room.endswith("に"):
        old, new = room[:-1].split("から", 1)
        return f"{new.strip()}  教室変更 元は {old.strip()}"
    return room


def timetable(a: dict) -> str:
    result, state = load()
    out = header(result, state)
    start = parse_day(a.get("date"))
    days = max(1, min(7, int(a.get("days") or 1)))
    tt, cal = result.get("timetable") or {}, result.get("calendar") or {}
    for i in range(days):
        d = start + dt.timedelta(days=i)
        out += ["", f"## {wday(d)}"]
        if d.isoformat() not in tt:
            out.append("この日の時間割は取得していません。取得した日から7日分だけあります")
            continue
        if cal.get(d.isoformat()):
            out.append(f"学年暦: {cal[d.isoformat()]}")
        items = tt[d.isoformat()]
        if not items:
            out.append("授業はありません")
        for e in items:
            p = f"{e['period']}限" if e["last"] == e["period"] else f"{e['period']}-{e['last']}限"
            room = room_text(e.get("room") or "")
            notes = [n.strip("[]［］") for n in e.get("notes") or []]
            notes = [n for n in notes if n not in room]
            parts = [room, *notes] + ([e["mode"]] if e.get("mode") and e["mode"] != "対面" else [])
            line = f"- {p} {kn.PERIOD_START.get(e['period'], '')}  {kn.short_subject(e['subject'])}"
            out.append(line + "".join(f"  {x}" for x in parts if x))
            if e.get("content"):
                body = " / ".join(ln.strip() for ln in e["content"].split("\n") if ln.strip())
                out.append(f"  {e.get('lecture') or ''} {body}".rstrip())
            else:
                out.append("  授業明細にこの日の回がありません")
    return "\n".join(out)


def lectures(a: dict) -> str:
    result, state = load()
    out = header(result, state)
    sub = ks.norm(a.get("subject"))
    if not sub:
        raise ValueError("subject を指定してください")
    all_subjects = result.get("subjects", [])
    subjects = [s for s in all_subjects if sub in ks.norm(s["name"])]
    if not subjects:
        names = "、".join(s["name"] for s in all_subjects) or "まだ取得していない"
        return "\n".join(out + ["", f"その名前の履修中の科目はありません。履修中: {names}"])
    cache = (state.get("kit_cache") or {}).get("lectures") or {}
    upcoming = a.get("upcoming_only", True)
    today = dt.date.today()
    for s in subjects:
        c = cache.get(s["risyu"]) or {}
        read = (c.get("fetched_at") or "まだ")[:16].replace("T", " ")
        out += ["", f"## {s['name']}  授業明細を読んだ時刻 {read}"]
        if c.get("unreachable"):
            out.append("講義ページが開けなかった科目です")
        shown = 0
        for lec in c.get("lectures") or []:
            d = ks.lecture_date(lec.get("date") or "", int(s["nendo"]))
            if upcoming and (not d or d < today):
                continue
            shown += 1
            when = wday(d) if d else (lec.get("date") or "日付なし")
            out.append(f"- {lec.get('label') or ''} {when} {lec.get('mode') or ''}".rstrip())
            if lec.get("content"):
                out.append("  内容: " + " / ".join(ln.strip() for ln in lec["content"].split("\n") if ln.strip()))
            if lec.get("method"):
                out.append("  方法: " + " / ".join(ln.strip() for ln in lec["method"].split("\n") if ln.strip()))
        if not shown:
            out.append("今日以降の回はありません" if upcoming else "授業明細がありません")
    return "\n".join(out)


# ---------------------------------------------------------------- 今すぐ取得

def reachable() -> bool:
    try:
        with socket.create_connection((kn.PORTAL_HOST, 443), timeout=5):
            return True
    except OSError:
        return False


def log_since(start: dt.datetime) -> str:
    try:
        with open(kn.LOG, encoding="utf-8") as f:
            lines = f.readlines()[-300:]
    except OSError:
        return ""
    s = start.strftime("%Y-%m-%d %H:%M:%S")
    return "".join(ln for ln in lines if ln[:19] >= s)


def start_sync() -> None:
    """kitnavi_sync.py --now を切り離して動かす。窓がもう動いていれば、そちらが request.json で引き受ける。"""
    py = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
    if not os.path.exists(py):
        py = sys.executable
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([py, os.path.join(HERE, "kitnavi_sync.py"), "--now"], cwd=HERE, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def fetch_now(a: dict) -> str:
    result, state = load()
    last = state.get("last_success_at")
    if last and kn.hours_since(last) * 60 < FETCH_MIN_INTERVAL_MIN:
        return "\n".join(header(result, state) + [
            "", f"前回の取得から{FETCH_MIN_INTERVAL_MIN}分たっていないので、KITナビは読み直していません。今の結果が最新です"])
    if not reachable():
        return "\n".join(header(result, state) + [
            "", "ポータルに届きません。VPN も学内Wi-Fiもつながっていないようです。上の時刻の結果を使ってください"])
    start = dt.datetime.now().replace(microsecond=0)
    problem_before = state.get("last_problem")
    start_sync()
    end = time.time() + FETCH_WAIT_SECONDS
    waiting_signin = False
    while time.time() < end:
        time.sleep(3)
        state = kn.load_json(kn.STATE, {})
        if (state.get("last_success_at") or "") >= start.isoformat():
            result = kn.load_json(kn.RESULT_JSON, {})
            return "\n".join(header(result, state) + [
                "", f"取得しました。未提出 {len(result.get('tasks', []))}件。中身は list_tasks や timetable で読めます"])
        problem = state.get("last_problem")
        if problem != problem_before and problem and "取得に失敗した" in problem:
            return "\n".join(header(result, state) + ["", "取得に失敗しました。上の時刻の結果を使ってください"])
        text = log_since(start)
        for word, msg in (("届かないので何もしない", "ポータルに届かなかったので取得していません"),
                          ("届かないので今回は取得しない", "ポータルに届かなかったので取得していません"),
                          ("サインインされなかった", "サインインされなかったので取得をやめました"),
                          ("止まった:", f"取得の途中で止まりました。{kn.LOG} を見てください")):
            if word in text:
                return "\n".join(header(result, state) + ["", msg])
        if "サインインを待つ" in text and not waiting_signin:
            waiting_signin = True
            end = max(end, time.time() + 60)
    tail = ("サインインを待っています。開いた Edge の窓でサインインすると続きます" if waiting_signin else
            "まだ取得中です。少しあとで list_tasks を呼ぶと新しい結果を読めます")
    return "\n".join(header(result, state) + ["", tail])


# ---------------------------------------------------------------- JSON-RPC

HANDLERS = {"list_tasks": list_tasks, "timetable": timetable, "lectures": lectures, "fetch_now": fetch_now}


def handle(msg: dict):
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "kitnavi", "version": "0.1.0"},
                "instructions": "KITナビ、金沢工業大学のポータルの未提出課題、時間割、授業明細を読む。読むだけ。"
                                "答えには取得時刻を添えること。新しくしたいときは fetch_now。"}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        fn = HANDLERS.get(name)
        if not fn:
            return {"content": [{"type": "text", "text": f"道具 {name} はありません"}], "isError": True}
        try:
            return {"content": [{"type": "text", "text": fn(args)}]}
        except (KeyError, ValueError, TypeError) as e:
            return {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
    raise LookupError(method)


def main() -> None:
    out = sys.stdout.buffer
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:  # 通知には返事をしない
            continue
        try:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
        except LookupError as e:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"未対応: {e}"}}
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32603, "message": str(e)}}
        out.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()


if __name__ == "__main__":
    main()
