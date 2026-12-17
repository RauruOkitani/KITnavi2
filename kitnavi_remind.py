"""締切の1時間前に Discord で知らせる。提出済みの課題も必ず知らせる。タスク KIT-Navi-Remind から5分ごとに動く。

  pythonw kitnavi_remind.py            締切まで remind_minutes 分以内で、まだ知らせていない課題を知らせる
  python  kitnavi_remind.py --dry-run  送らずに、送る内容を画面に出すだけ。控えも進めない

KITナビは開かない。最後に取得した result.json を読むだけなので、提出したかどうかはその取得の時点のもの。
知らせた課題は remind.json に控え、同じ締切では二度知らせない。Discord に送れなかったときは控えず、次の回に送り直す。
PC が眠っていて1時間前を過ぎても、締切の前に起きればその時点で知らせる。締切を過ぎたものは知らせない。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitnavi_sync as kn  # noqa: E402

REMIND = os.path.join(kn.HERE, "remind.json")
KEEP_DAYS = 3  # 控えを残す日数


def due_items(result: dict, now: dt.datetime, minutes: int) -> list[dict]:
    """締切まで minutes 分以内の課題。未提出も提出済みも入れる。締切を過ぎたものは入れない。"""
    now_s = now.strftime("%Y-%m-%d %H:%M")
    end_s = (now + dt.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")
    items = []
    for x in result.get("tasks", []):
        d = x.get("deadline")
        if d and now_s < d <= end_s:
            items.append({**x, "deadline": d, "done": False})
    for x in result.get("submitted", []):
        d = x.get("end")
        if d and now_s < d <= end_s:
            items.append({**x, "deadline": d, "done": True, "estimated": False})
    items.sort(key=lambda x: (x["deadline"], x["done"]))
    return items


def remind_key(x: dict) -> str:
    """締切が変われば別の知らせにする。提出したかどうかでは分けない。"""
    return f"{x.get('ikey') or x['subject'] + '|' + x['title']}|{x['deadline']}"


def left_text(deadline: str, now: dt.datetime) -> str:
    mins = int((dt.datetime.strptime(deadline, "%Y-%m-%d %H:%M") - now).total_seconds() // 60)
    return f"あと{mins // 60}時間{mins % 60}分" if mins >= 60 else f"あと{max(mins, 0)}分"


def message(items: list[dict], now: dt.datetime, fetched_at: str | None) -> str:
    left = [x for x in items if not x["done"]]
    out = [f"**締切まで1時間  {now.month}/{now.day} {'月火水木金土日'[now.weekday()]} {now:%H:%M}**"]
    for x in items:
        state = "提出済み" if x["done"] else "**未提出**"
        est = "  締切は推定" if x.get("estimated") else ""
        out.append(f"`{x['deadline'][11:]} {left_text(x['deadline'], now)}`  **{kn.short_subject(x['subject'])}**  {state}")
        out.append(f"{kn.INDENT}{x['title']}{est}")
    out.append("")
    out.append(f"未提出 {len(left)}件、提出済み {len(items) - len(left)}件")
    if fetched_at:
        out.append(f"提出したかどうかは {fetched_at[5:].replace('-', '/')} の取得の時点です")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", help="試し用の今の時刻 YYYY-MM-DD HH:MM")
    args = ap.parse_args()
    cfg = kn.load_config()
    if not cfg.get("remind", True):
        return
    now = dt.datetime.strptime(args.now, "%Y-%m-%d %H:%M") if args.now else dt.datetime.now()
    result = kn.load_json(kn.RESULT_JSON, {})
    if not result:
        return
    sent = kn.load_json(REMIND, {}).get("sent") or {}
    cutoff = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    sent = {k: v for k, v in sent.items() if v >= cutoff}
    items = [x for x in due_items(result, now, int(cfg.get("remind_minutes", 60))) if remind_key(x) not in sent]
    if not items:
        return
    msg = message(items, now, result.get("fetched_at"))
    if args.dry_run:
        print(msg)
        return
    # 未提出があるときだけメンションを付ける
    if kn.discord(msg, cfg, mention=any(not x["done"] for x in items)):
        stamp = now.isoformat(timespec="seconds")
        sent.update({remind_key(x): stamp for x in items})
        kn.save_json(REMIND, {"sent": sent})
        kn.log(f"締切前の知らせ: 未提出 {sum(not x['done'] for x in items)} 件、提出済み {sum(x['done'] for x in items)} 件")


if __name__ == "__main__":
    main()
