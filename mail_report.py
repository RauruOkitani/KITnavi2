"""自分あての朝のメールの中身を作る。送るのは gmail_send.py。

  python mail_report.py      今の result.json からメールの見本 メールの見本.html を作る。送らない

入れるもの
  前回のメールからの変更、未提出の課題すべて、7日分の時間割と授業内容、科目ごとの今後の授業明細、
  提出済みの課題、取得の状態
入れないもの
  期限切れの未提出、講義ページを開けなかった科目  2026-12-16 ユーザーの指定
"""
from __future__ import annotations

import datetime as dt
import html
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import kitnavi_scrape as ks  # noqa: E402
import kitnavi_sync as kn  # noqa: E402

WEEK = "月火水木金土日"
PREVIEW = os.path.join(HERE, "メールの見本.html")


def wday(d: dt.date) -> str:
    return f"{d.month}/{d.day} {WEEK[d.weekday()]}"


def lines_of(text: str | None) -> list[str]:
    return [ln.strip() for ln in (text or "").split("\n") if ln.strip()]


def room_text(room: str) -> str:
    """教室変更は 元の教室から新しい教室に の形で来るので、新しい教室を先にする。"""
    if "から" in room and room.endswith("に"):
        old, new = room[:-1].split("から", 1)
        return f"{new.strip()}  教室変更 元は {old.strip()}"
    return room


class Doc:
    """文字だけの版と HTML の版を同時に組み立てる。"""

    def __init__(self):
        self.text: list[str] = []
        self.html: list[str] = []

    def h1(self, s: str) -> None:
        self.text += [s, "=" * 40]
        self.html.append(f'<h1 style="font-size:20px;margin:0 0 4px">{html.escape(s)}</h1>')

    def h2(self, s: str) -> None:
        self.text += ["", f"■ {s}"]
        self.html.append(f'<h2 style="font-size:17px;margin:22px 0 6px;padding-bottom:3px;'
                         f'border-bottom:2px solid #446">{html.escape(s)}</h2>')

    def h3(self, s: str) -> None:
        self.text += ["", f"[{s}]"]
        self.html.append(f'<h3 style="font-size:15px;margin:14px 0 4px;color:#334">{html.escape(s)}</h3>')

    def p(self, s: str, *, muted: bool = False) -> None:
        self.text.append(s)
        style = "margin:2px 0;color:#667" if muted else "margin:2px 0"
        self.html.append(f'<p style="{style}">{html.escape(s)}</p>')

    def table(self, head: list[str], rows: list[list[str]], text_rows: list[str]) -> None:
        self.text += text_rows
        th = "".join(f'<th style="text-align:left;padding:4px 8px;background:#eef;border:1px solid #ccd">'
                     f"{html.escape(h)}</th>" for h in head)
        body = "".join("<tr>" + "".join(f'<td style="padding:4px 8px;border:1px solid #ccd;vertical-align:top">'
                                        f"{html.escape(c).replace(chr(10), '<br>')}</td>" for c in r) + "</tr>"
                       for r in rows)
        self.html.append(f'<table style="border-collapse:collapse;font-size:14px;margin:4px 0">'
                         f"<tr>{th}</tr>{body}</table>")


def task_row(x: dict, when: str) -> tuple[list[str], str]:
    note = "、".join(t for t in (x.get("kind"), x.get("lecture") and f"{x['lecture']}の課題",
                                 "締切は推定" if x.get("estimated") else "") if t)
    subj = kn.short_subject(x["subject"])
    return [when, subj, x["title"], note], f"- {when}  {subj}  {x['title']}" + (f"  {note}" if note else "")


def build(result: dict, state: dict, now: dt.datetime, known: dict | None) -> tuple[str, str, str, dict]:
    """(件名, 文字だけの本文, HTML の本文, 今の締切の控え) を返す。known は前回のメールのときの控え。"""
    now_s = now.strftime("%Y-%m-%d %H:%M")
    d0 = now.date()
    tasks = [x for x in result.get("tasks", []) if not x["overdue"] and (not x["deadline"] or x["deadline"] >= now_s)]

    def day(x):
        return dt.datetime.strptime(x["deadline"], "%Y-%m-%d %H:%M").date() if x["deadline"] else None

    d1, d7 = d0 + dt.timedelta(days=1), d0 + dt.timedelta(days=7)
    groups = [("今日まで", [x for x in tasks if day(x) == d0]),
              ("明日まで", [x for x in tasks if day(x) == d1]),
              ("7日以内", [x for x in tasks if day(x) and d1 < day(x) <= d7]),
              ("それより先", [x for x in tasks if not day(x) or day(x) > d7])]
    soon = sum(1 for x in tasks if day(x) and day(x) <= d0 + dt.timedelta(days=3))
    subject = f"KITナビ {wday(d0)} 3日以内の締切 {soon}件 未提出 {len(tasks)}件"

    doc = Doc()
    doc.h1(f"KITナビ  {wday(d0)}")
    doc.p(f"取得時刻 {result.get('fetched_at', '?')}", muted=True)

    # 前回のメールからの変更
    known_now = {kn.task_key(x): x["deadline"] for x in result.get("tasks", [])}
    if known is not None:
        new = [x for x in tasks if kn.task_key(x) not in known]
        moved = [(known[kn.task_key(x)], x) for x in tasks
                 if kn.task_key(x) in known and known[kn.task_key(x)] != x["deadline"]]
        doc.h2("前回のメールからの変更")
        if not new and not moved:
            doc.p("新しい課題と締切の変更はありません")
        if new:
            doc.h3(f"新しい課題 {len(new)}件")
            rows = [task_row(x, kn.short_dt(x["deadline"])) for x in new]
            doc.table(["締切", "科目", "課題", "メモ"], [r for r, _ in rows], [t for _, t in rows])
        if moved:
            doc.h3(f"締切の変更 {len(moved)}件")
            rows = [task_row(x, f"{kn.short_dt(old)} → {kn.short_dt(x['deadline'])}") for old, x in moved]
            doc.table(["締切", "科目", "課題", "メモ"], [r for r, _ in rows], [t for _, t in rows])

    # 未提出の課題
    doc.h2(f"未提出の課題 {len(tasks)}件")
    for title, items in groups:
        if not items:
            continue
        doc.h3(f"{title} {len(items)}件")
        time_only = title in ("今日まで", "明日まで")
        rows = [task_row(x, x["deadline"][11:] if time_only else
                         (kn.short_dt(x["deadline"]) if x["deadline"] else "締切不明")) for x in items]
        doc.table(["締切", "科目", "課題", "メモ"], [r for r, _ in rows], [t for _, t in rows])
    if not tasks:
        doc.p("未提出の課題はありません")

    # 時間割
    tt, cal = result.get("timetable") or {}, result.get("calendar") or {}
    doc.h2("時間割 7日分")
    for i in range(7):
        d = d0 + dt.timedelta(days=i)
        key = d.isoformat()
        doc.h3(("今日 " if i == 0 else "明日 " if i == 1 else "") + wday(d))
        if key not in tt:
            doc.p("この日の時間割は取得していません", muted=True)
            continue
        if cal.get(key):
            doc.p(f"学年暦: {cal[key]}")
        items = tt[key]
        if not items:
            doc.p("授業はありません", muted=True)
            continue
        rows, trows = [], []
        for e in items:
            p = f"{e['period']}限" if e["last"] == e["period"] else f"{e['period']}-{e['last']}限"
            p += f" {kn.PERIOD_START.get(e['period'], '')}"
            room = room_text(e.get("room") or "")
            notes = [n.strip("[]［］") for n in e.get("notes") or []]
            notes = [n for n in notes if n not in room]
            if e.get("mode") and e["mode"] != "対面":
                notes.append(e["mode"])
            place = "  ".join(x for x in (room, *notes) if x)
            content = lines_of(e.get("content")) or ["授業明細にこの日の回がありません"]
            head = e.get("lecture") or ""
            subj = kn.short_subject(e["subject"])
            rows.append([p, subj, place, "\n".join(([head] if head else []) + content)])
            trows.append(f"- {p}  {subj}" + (f"  {place}" if place else ""))
            trows += [f"    {ln}" for ln in ([head] if head else []) + content]
        doc.table(["時限", "科目", "教室", "内容"], rows, trows)

    # 授業明細
    cache = (state.get("kit_cache") or {}).get("lectures") or {}
    doc.h2("科目ごとの今後の授業")
    for s in result.get("subjects", []):
        c = cache.get(s["risyu"]) or {}
        up = []
        for lec in c.get("lectures") or []:
            d = ks.lecture_date(lec.get("date") or "", int(s["nendo"]))
            if d and d >= d0:
                up.append((d, lec))
        if not up:
            continue
        doc.h3(kn.short_subject(s["name"]))
        rows, trows = [], []
        for d, lec in up:
            label = "\n".join(x for x in (lec.get("label"), wday(d), lec.get("mode")) if x)
            rows.append([label, "\n".join(lines_of(lec.get("content"))), "\n".join(lines_of(lec.get("method")))])
            trows.append(f"- {lec.get('label') or ''} {wday(d)} {lec.get('mode') or ''}".rstrip())
            trows += [f"    {ln}" for ln in lines_of(lec.get("content"))]
            trows += [f"    方法: {ln}" for ln in lines_of(lec.get("method"))]
        doc.table(["回", "内容", "方法"], rows, trows)

    # 提出済み
    done = result.get("submitted", [])
    doc.h2(f"提出済みの課題 {len(done)}件")
    counts = result.get("submitted_counts") or {}
    if counts:
        rows = [[kn.short_subject(k), f"{v}件"] for k, v in counts.items()]
        doc.table(["科目", "提出済み"], rows, [f"- {a}  {b}" for a, b in rows])
    week_ago = (now - dt.timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    recent = sorted((x for x in done if (x.get("end") or "") >= week_ago), key=lambda x: x.get("end") or "")
    if recent:
        doc.h3(f"締切が1週間前より後の提出済み {len(recent)}件")
        rows = [[kn.short_dt(x["end"]) if x.get("end") else "?", kn.short_subject(x["subject"]), x["title"]]
                for x in recent]
        doc.table(["締切", "科目", "課題"], rows, [f"- {a}  {b}  {c}" for a, b, c in rows])

    # 状態
    doc.h2("取得の状態")
    doc.p(f"取得時刻 {result.get('fetched_at', '?')}")
    if state.get("auto_signin_stopped"):
        doc.p(f"自動サインインは {state['auto_signin_stopped'][:16].replace('T', ' ')} から止まっています。"
              "資格情報の保存.cmd で保存し直すと再開します")
    else:
        doc.p("自動サインインは動いています")
    if state.get("last_problem"):
        doc.p(f"直近の問題: {state['last_problem']}")
    doc.p(f"このメールは {HERE} の KitNavi が自動で送っています", muted=True)

    text = "\n".join(doc.text) + "\n"
    body = ('<html><body style="font-family:\'Yu Gothic UI\',\'Hiragino Sans\',sans-serif;color:#222;'
            'line-height:1.5;max-width:900px">' + "\n".join(doc.html) + "</body></html>")
    return subject, text, body, known_now


def preview() -> str:
    result = kn.load_json(kn.RESULT_JSON, {})
    state = kn.load_json(kn.STATE, {})
    subject, _, body, _ = build(result, state, dt.datetime.now(), (state.get("mail") or {}).get("known"))
    head = f"<head><meta charset='utf-8'><title>{html.escape(subject)}</title></head><body"
    with open(PREVIEW, "w", encoding="utf-8") as f:
        f.write(body.replace("<body", head, 1))
    return subject


if __name__ == "__main__":
    print("件名:", preview())
    print("見本:", PREVIEW)
