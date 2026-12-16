"""KITナビから今学期の履修中科目の未提出課題と提出期間を集める。kitnavi_sync.py から呼ぶ。

見るだけ。提出・送信・削除・設定変更のボタンは押さない。押すのは次の画面移動だけ。
  - ポータル上部の KITナビ タブ
  - KITナビの 課題状況照会 ボタンと、その画面の期間指定の 検索
  - 履修中 (緑) の科目のマス → 講義ページ (eシラバス照会)
  - 授業明細の【未提出】のリンク → 課題のダイアログ (提出期間を読むだけで、ダイアログのボタンは押さない)
  - ポータルの 時間割 ページ KITP00600 を開いて読み、トップに戻る

サインインはユーザーが自分でする。サインインしたポータルのタブは閉じない。
ページを開く回数を減らすため、一度読んだ提出期間と授業明細は cache に覚えておく。
  - 課題状況照会の開始と終了が前回と同じ課題は、詳細ページを開き直さない
  - 授業明細 (講義日と授業予定) は refresh_days 日ごとに全科目を読み直す
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

PORTAL_URL = "https://navi.mars.kanazawa-it.ac.jp/portal/student/"

SCHEDULE_WORDS = ("小テスト", "試験", "プレゼン", "発表", "動画", "視聴", "オンデマンド")
SKIP_KINDS = ("自己点検",)


class NotSignedIn(Exception):
    """KITナビにサインインしていない、またはサインインが切れた。"""


def norm(s: str | None) -> str:
    return "".join(unicodedata.normalize("NFKC", s or "").split()).lower()


def parse_dt(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    s = s.strip().replace("-", "/")
    for f in ("%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            pass
    return None


def fmt(d: dt.datetime | None) -> str | None:
    return d.strftime("%Y-%m-%d %H:%M") if d else None


def term_range(today: dt.date) -> tuple[dt.date, dt.date]:
    """今学期の範囲。後学期は 9/1〜3/31、前学期は 4/1〜8/31。"""
    if today.month >= 9:
        return dt.date(today.year, 9, 1), dt.date(today.year + 1, 3, 31)
    if today.month <= 3:
        return dt.date(today.year - 1, 9, 1), dt.date(today.year, 3, 31)
    return dt.date(today.year, 4, 1), dt.date(today.year, 8, 31)


def dkey(r: dict) -> str:
    """課題状況照会の1行を表す鍵。開始か終了が変われば別の鍵になり、詳細を読み直す。"""
    return f"{r['risyu']}|{r['title']}|{r['start']}|{r['end']}"


def ikey(r: dict) -> str:
    """課題を見分ける鍵。締切が変わっても同じ課題とみなすため、終了は含めない。"""
    return f"{r['risyu']}|{norm(r['title'])}|{fmt(parse_dt(r['start'])) or ''}"


# ---------------------------------------------------------------- ポータル

def is_signed_in(page) -> bool:
    try:
        if "navi.mars.kanazawa-it.ac.jp/portal/student" not in page.url:
            return False
        return page.evaluate(
            "() => !document.querySelector('input[name=pw]')"
            " && !!document.querySelector(\"a[href='javascript:document.headerKitNaviForm.submit()']\")")
    except Exception:
        return False


def close_others(ctx, portal) -> None:
    """ポータル以外のタブ (eシラバス) を閉じる。ポータルのタブは閉じない。"""
    for pg in list(ctx.pages):
        if pg != portal:
            pg.close()


def open_kitnavi(portal) -> None:
    """ポータル上部の KITナビ タブを押す。サインインが切れていればここで分かる。"""
    if not is_signed_in(portal):
        raise NotSignedIn()
    portal.click("a[href='javascript:document.headerKitNaviForm.submit()']")
    portal.wait_for_load_state("domcontentloaded")
    portal.wait_for_timeout(1500)
    if "/portal/student" not in portal.url or portal.locator("input[name=pw]").count():
        raise NotSignedIn()
    pc = portal.locator("#transportToPC")
    if pc.count() and pc.first.is_visible():  # スマホ表示なら PC 版にする
        pc.first.click()
        portal.wait_for_timeout(1500)
    try:
        portal.wait_for_selector(".kadaijoukyouBtn", timeout=20000)
    except Exception:
        raise NotSignedIn()


def green_subjects(portal) -> list[dict]:
    """履修中 (緑) のマス。科目名はマスの title から取る (表示は途中で切れているため)。"""
    return portal.evaluate("""() => {
      const m = new Map();
      for (const td of document.querySelectorAll('td.kmkLine.rsColor')) {
        const sp = td.querySelector('span[title]');
        const title = sp ? sp.getAttribute('title') : '';
        if (!/履修中/.test(title) || m.has(td.dataset.risyu)) continue;
        m.set(td.dataset.risyu, {risyu: td.dataset.risyu, nendo: td.dataset.nendo, housou: td.dataset.housou,
                                 name: title.split('<br>')[0].trim()});
      }
      return [...m.values()];
    }""")


# ---------------------------------------------------------------- 課題状況照会

_ROWS_JS = """() => {
  const t = document.querySelector('#DTDashboardMyList');
  if (!t) return [];
  const nodes = (window.jQuery && jQuery.fn.dataTable && jQuery.fn.dataTable.isDataTable(t))
    ? jQuery(t).DataTable().rows().nodes().toArray() : [...t.querySelectorAll('tbody tr')];
  return nodes.map(tr => {
    const c = [...tr.cells].map(td => td.textContent.trim().replace(/\\s+/g, ' '));
    const b = tr.querySelector('button[onclick*=openESyllabus]');
    const m = b ? b.getAttribute('onclick').match(/openESyllabus\\('(\\d+)','([^']+)'\\)/) : null;
    return {subject: c[0], kind: c[1], title: c[2], start: c[3], end: c[4], status: c[5],
            nendo: m && m[1], risyu: m && m[2]};
  }).filter(r => r.title);
}"""


def dashboard_rows(ctx, portal, today: dt.date, log) -> list[dict]:
    """課題状況照会を開き、学期の初め〜今日 と 今日〜学期末 の2回検索した行を合わせて返す。"""
    close_others(ctx, portal)
    with ctx.expect_page(timeout=30000) as info:
        portal.click(".kadaijoukyouBtn")
    dash = info.value
    try:
        dash.wait_for_load_state("domcontentloaded")
        dash.wait_for_selector("#DashboardMyListSearch", timeout=30000)
        start, end = term_range(today)
        rows: dict[str, dict] = {}
        for s, e in ((start, today), (today, end)):
            dash.evaluate("() => { const t = document.querySelector('#DTDashboardMyList'); if (t) t.dataset.old = '1'; }")
            dash.fill("input[name=TARGET_START_DATE]", s.isoformat())
            dash.fill("input[name=TARGET_END_DATE]", e.isoformat())
            kind7 = dash.locator("input[name=REPORT_KIND7]")  # 自己点検は件数が多いので外す
            if kind7.count() and kind7.is_checked():
                kind7.uncheck()
            dash.click("#DashboardMyListSearch [onclick^='searchReportList']")
            dash.wait_for_function(
                "() => { const t = document.querySelector('#DTDashboardMyList'); return t && !t.dataset.old; }",
                timeout=30000)
            dash.wait_for_timeout(800)
            got = dash.evaluate(_ROWS_JS)
            log(f"課題状況照会 {s}〜{e}: {len(got)} 件")
            for r in got:
                rows[dkey(r)] = r
            dash.wait_for_timeout(1000)
    finally:
        dash.close()
    return [r for r in rows.values() if "対象外" not in r["title"] and r["risyu"]]


# ---------------------------------------------------------------- 講義ページ

_LECTURE_JS = """() => {
  const first = document.querySelector('tr[id^=detail]');
  if (!first) return {lectures: [], links: []};
  const table = first.closest('table');
  const lectures = [], links = [];
  let cur = null;
  for (const tr of table.rows) {
    if (tr.id && tr.id.startsWith('detail')) {
      const c0 = tr.cells[0];
      const divs = c0 ? [...c0.querySelectorAll('div')].map(d => d.textContent.trim()) : [];
      cur = {no: tr.id.slice(6), label: c0 ? c0.firstChild.textContent.trim() : '',
             date: divs[0] || '', mode: divs[1] || '',
             content: tr.cells[1] ? tr.cells[1].innerText.trim() : '',
             method: tr.cells[2] ? tr.cells[2].innerText.trim() : ''};
      lectures.push(cur);
    }
    for (const a of tr.querySelectorAll('.SyllabusReport a')) {
      const sp = a.nextElementSibling;
      links.push({lecture_no: cur ? cur.no : null, href: a.getAttribute('href') || '',
                  text: a.textContent.trim(), status: sp ? sp.textContent.trim() : ''});
    }
  }
  return {lectures, links};
}"""


def open_lecture(ctx, portal, risyu: str):
    """緑のマスを押して講義ページを開く。開かなければ None。"""
    close_others(ctx, portal)
    cell = portal.locator(f"td.kmkLine.rsColor[data-risyu='{risyu}']:not(.toPageSyllabus)").first
    try:
        with ctx.expect_page(timeout=20000) as info:
            cell.click()
        lec = info.value
    except Exception:
        return None
    lec.wait_for_load_state("domcontentloaded")
    try:
        lec.wait_for_selector("tr[id^=detail]", timeout=20000)
    except Exception:
        pass  # 開いたが授業明細が無い。呼んだ側で判断する
    return lec


def lecture_date(text: str, nendo: int) -> dt.date | None:
    m = re.search(r"(\d{1,2})月(\d{1,2})日", text or "")
    if not m:
        return None
    mo, d = int(m.group(1)), int(m.group(2))
    try:
        return dt.date(nendo if mo >= 4 else nendo + 1, mo, d)
    except ValueError:
        return None


_DT = r"\d{4}/\d{1,2}/\d{1,2}(?: \d{1,2}:\d{2}(?::\d{2})?)?"
_PERIOD_RE = re.compile(rf"(?:提出|回答|受験|実施|公開)期間\s*({_DT})?\s*[～~〜]\s*({_DT})?")
_NAME_RE = re.compile(r"(?:レポート名称|レポート名|アンケート名|課題名|テスト名|クイズ名|名称)\s*\t?\s*([^\n]+)")


def read_dialog(lec, href: str, title: str) -> dict:
    """【未提出】のリンクを押し、開いたダイアログから提出期間を読む。ダイアログのボタンは押さない。"""
    clear = "() => document.querySelectorAll('.ui-dialog, .ui-widget-overlay').forEach(d => d.remove())"
    lec.evaluate(clear)
    urls: list[str] = []

    def on_req(r):
        if "/eSylla/" in r.url and "/resources/" not in r.url:
            urls.append(r.url)

    lec.on("request", on_req)
    try:
        lec.locator(f"a[href=\"{href}\"]").first.click()
        # 古いダイアログを読まないよう、押した課題の名前が入ったダイアログが出るまで待つ
        lec.wait_for_function(
            "t => [...document.querySelectorAll('.ui-dialog')].some(d => d.innerText.replace(/\\s+/g, '').includes(t))",
            arg=re.sub(r"\s+", "", title), timeout=20000)
        text = lec.evaluate("() => { const ds = [...document.querySelectorAll('.ui-dialog')]; return ds.length ? ds[ds.length - 1].innerText : ''; }")
    finally:
        lec.remove_listener("request", on_req)
        lec.evaluate(clear)
    # 学籍番号・氏名の行は持ち出さない
    text = "\n".join(l for l in text.splitlines() if not re.search("学籍番号|学生氏名|クラス名列", l))
    m = _PERIOD_RE.search(text)
    n = _NAME_RE.search(text)
    name = n.group(1).strip() if n else ""
    if name and norm(name) != norm(title) and norm(title) not in norm(name):
        raise ValueError(f"ダイアログの課題名が違う: {name}")
    return {"start": m.group(1) if m else None, "end": m.group(2) if m else None,
            "url": urls[0] if urls else None}


def link_id(href: str) -> str | None:
    m = re.search(r"exec\w+\('([^']+)'", href)
    if m and re.match(r"^[A-Z]\d{6,}$", m.group(1)):
        return m.group(1)
    return None


def split_link_text(text: str) -> tuple[str, str]:
    m = re.match(r"^【(.+?)】：?(.*)$", text.strip())
    return (m.group(1), m.group(2).strip()) if m else ("", text.strip())


# ---------------------------------------------------------------- 締切の推定

def find_lecture(lectures: list[dict], nendo: int, lecture_no: str | None, start: dt.datetime | None):
    if lecture_no:
        for i, l in enumerate(lectures):
            if l["no"] == lecture_no:
                return i
    if start:  # 講義日の朝に開く課題は、開始日 = 講義日
        best = None
        for i, l in enumerate(lectures):
            d = lecture_date(l["date"], nendo)
            if d and d <= start.date():
                best = i
        return best
    return None


def estimate_deadline(lectures: list[dict], idx: int | None, nendo: int) -> dt.datetime | None:
    """次の講義の前日 23:59。次の講義が無ければ、その講義の6日後 23:59。"""
    if idx is None:
        return None
    this = lecture_date(lectures[idx]["date"], nendo)
    for l in lectures[idx + 1:]:
        nxt = lecture_date(l["date"], nendo)
        if nxt and (this is None or nxt > this):
            return dt.datetime.combine(nxt - dt.timedelta(days=1), dt.time(23, 59))
    if this:
        return dt.datetime.combine(this + dt.timedelta(days=6), dt.time(23, 59))
    return None


def needs_estimate(subject: str, kind: str, end: dt.datetime | None, estimate_subjects) -> bool:
    """本当の期限が出ない課題か。締切が無いもの、または指定の科目の毎週の課題 (ポートフォリオは除く)。"""
    if end is None:
        return True
    if kind == "ポートフォリオ":
        return False
    return any(norm(s) in norm(subject) for s in estimate_subjects)


# ---------------------------------------------------------------- 1回分の取得

# ---------------------------------------------------------------- 時間割

TIMETABLE_URL = PORTAL_URL + "KITP00600"
# サインイン中のトップ。PORTAL_URL に移るとログイン画面になりサインインが切れるので、戻るときはこちら
TOP_URL = PORTAL_URL + "top"

_TIMETABLE_JS = r"""() => {
  const t = [...document.querySelectorAll('table')].find(t => t.rows.length > 2 &&
      t.rows[0].cells.length > 1 && /\d{1,2}\/\d{1,2}/.test(t.rows[0].cells[1].innerText));
  if (!t) return null;
  const days = [...t.rows[0].cells].slice(1).map(td => td.innerText.replace(/\s+/g, ' ').trim());
  const calendar = {}, slots = [];
  for (const tr of [...t.rows].slice(1)) {
    const head = tr.cells[0] ? tr.cells[0].innerText.trim() : '';
    [...tr.cells].slice(1).forEach((td, i) => {
      if (!/^\d+$/.test(head)) {
        const s = td.innerText.replace(/\s+/g, ' ').trim();
        if (s) calendar[days[i]] = s;
        return;
      }
      for (const part of td.innerHTML.split(/<hr[^>]*>/i)) {
        const div = document.createElement('div');
        div.innerHTML = part;
        const ps = [...div.querySelectorAll('p')];
        const notes = [...div.querySelectorAll('span')].map(s => s.innerText.trim()).filter(Boolean);
        div.querySelectorAll('span').forEach(s => s.remove());
        const txt = p => p ? p.innerText.replace(/\s+/g, ' ').trim() : '';
        const lines = ps.map(txt).filter(Boolean);
        ps.forEach(p => p.remove());
        const subject = div.innerText.replace(/\s+/g, ' ').trim();
        if (!subject) continue;
        slots.push({day: days[i], period: Number(head), subject, lines, notes});
      }
    });
  }
  return {days, calendar, slots};
}"""


def _md_date(text: str, today: dt.date) -> dt.date | None:
    """12/16 のような日付に年を補う。今日に近い年にする。"""
    m = re.search(r"(\d{1,2})/(\d{1,2})", text or "")
    if not m:
        return None
    mo, d = int(m.group(1)), int(m.group(2))
    best = None
    for y in (today.year - 1, today.year, today.year + 1):
        try:
            c = dt.date(y, mo, d)
        except ValueError:
            continue
        if best is None or abs((c - today).days) < abs((best - today).days):
            best = c
    return best


def read_timetable(portal, today: dt.date, log) -> dict | None:
    """ポータルの時間割 (今日から7日分) を読む。読み終えたらポータルのトップに戻る。見るだけ。"""
    portal.goto(TIMETABLE_URL, wait_until="domcontentloaded")
    if portal.locator("input[name=pw]").count():
        raise NotSignedIn()
    try:
        portal.wait_for_selector("table th", timeout=15000)
    except Exception:
        pass
    portal.wait_for_timeout(1000)
    raw = portal.evaluate(_TIMETABLE_JS)
    portal.goto(TOP_URL, wait_until="domcontentloaded")
    portal.wait_for_timeout(1000)
    if not raw:
        log("時間割の表が見つからなかった")
        return None
    slots = []
    for s in raw["slots"]:
        day = _md_date(s["day"], today)
        if not day:
            continue
        # マスの中は 科目名、教員 (多いと何段にもなる)、教室 の順。教室は最後の段で、番号や室の字を含む
        lines = s.pop("lines", [])
        room = lines[-1] if lines and re.search(r"[0-9０-９]|室|ホール|教室", lines[-1]) else ""
        teachers = lines[:-1] if room else lines
        slots.append({**s, "teacher": " ".join(teachers), "room": room, "date": day.isoformat()})
    calendar = {}
    for k, v in raw["calendar"].items():
        day = _md_date(k, today)
        if day:
            calendar[day.isoformat()] = v
    log(f"時間割: {len(slots)} コマ")
    return {"read_at": dt.datetime.now().isoformat(timespec="seconds"), "slots": slots, "calendar": calendar}


def match_subject(name: str, greens: list[dict]) -> dict | None:
    """時間割の科目名を履修中の科目に合わせる。時間割の名前は後ろに学科名などが付くことがある。"""
    n = norm(name)
    best = None
    for g in greens:
        gn = norm(g["name"])
        if gn and n.startswith(gn) and (not best or len(gn) > len(norm(best["name"]))):
            best = g
    return best


def timetable_days(tt: dict | None, greens: list[dict], lecs: dict, days: list[dt.date]) -> dict:
    """日付ごとの授業。授業明細からその日の回と内容を付ける。

    1つのマスに複数の科目があるときは、授業明細でその日に回がある科目だけを残す。
    どれにも回が無ければ全部残す。同じ科目が続くコマは1つにまとめる。
    """
    out: dict = {}
    if not tt:
        return out
    for day in days:
        cells: dict = {}
        for s in tt["slots"]:
            if s["date"] == day.isoformat():
                cells.setdefault(s["period"], []).append(s)
        items: list = []
        for period in sorted(cells):
            entries = []
            for s in cells[period]:
                g = match_subject(s["subject"], greens)
                lec = None
                if g:
                    for l in (lecs.get(g["risyu"]) or {}).get("lectures") or []:
                        if lecture_date(l["date"], int(g["nendo"])) == day:
                            lec = l
                            break
                entries.append({"period": period, "last": period, "subject": g["name"] if g else s["subject"],
                                "room": s["room"], "notes": s["notes"],
                                "lecture": lec["label"] if lec else None,
                                "content": lec["content"] if lec else None,
                                "mode": lec["mode"] if lec else None})
            if len(entries) > 1 and any(e["lecture"] for e in entries):
                entries = [e for e in entries if e["lecture"]]
            for e in entries:
                prev = next((p for p in reversed(items) if p["subject"] == e["subject"]), None)
                if prev and prev["last"] == period - 1:
                    prev["last"] = period
                else:
                    items.append(e)
        out[day.isoformat()] = items
    return out


def collect(ctx, portal, cache: dict, *, estimate_subjects=("プロジェクトデザイン実践",),
            refresh_days: int = 7, log=print) -> dict:
    now = dt.datetime.now()
    today = now.date()
    tt = None
    try:
        close_others(ctx, portal)
        tt = read_timetable(portal, today, log)
    except NotSignedIn:
        raise
    except Exception as e:
        log(f"時間割を読めなかった: {type(e).__name__} {e}")
        try:
            portal.goto(TOP_URL, wait_until="domcontentloaded")
        except Exception:
            pass
    if tt:
        cache["timetable"] = tt
    else:
        tt = cache.get("timetable")  # 読めなかったときは前に読んだものを使う
    open_kitnavi(portal)
    greens = green_subjects(portal)
    log(f"履修中の科目: {len(greens)}")
    by_risyu = {g["risyu"]: g for g in greens}

    rows = [r for r in dashboard_rows(ctx, portal, today, log) if r["risyu"] in by_risyu]
    pending = [r for r in rows if "提出済" not in r["status"]]
    submitted = [r for r in rows if "提出済" in r["status"]]

    details: dict = cache.setdefault("details", {})
    lecs: dict = cache.setdefault("lectures", {})
    live_keys = {dkey(r) for r in rows}
    for k in list(details):  # 一覧から消えた課題は忘れる
        if k not in live_keys:
            del details[k]

    def stale(risyu):
        f = (lecs.get(risyu) or {}).get("fetched_at")
        return not f or (now - dt.datetime.fromisoformat(f)).days >= refresh_days

    def cached(k):
        d = details.get(k)
        if not d:
            return False
        # 詳細が無かった課題は、refresh_days 日たったら読み直す
        return not d.get("none") or (now - dt.datetime.fromisoformat(d["read_at"])).days < refresh_days

    uncached = {}
    for r in pending:
        if not cached(dkey(r)):
            uncached.setdefault(r["risyu"], []).append(r)
    targets = [g for g in greens if g["risyu"] in uncached or stale(g["risyu"])]
    log(f"開く講義ページ: {len(targets)} 科目 (詳細を読む課題 {sum(len(v) for v in uncached.values())} 件)")

    problems = []
    for g in targets:
        risyu, nendo = g["risyu"], int(g["nendo"])
        lec = open_lecture(ctx, portal, risyu)
        if lec is None:
            lecs[risyu] = {"fetched_at": now.isoformat(timespec="seconds"), "lectures": [],
                           "unreachable": "講義ページが開かなかった"}
            log(f"開けなかった: {g['name']}")
            continue
        try:
            data = lec.evaluate(_LECTURE_JS)
            lecs[risyu] = {"fetched_at": now.isoformat(timespec="seconds"), "lectures": data["lectures"],
                           "unreachable": None if data["lectures"] else "授業明細が見つからなかった"}
            want = {norm(r["title"]) for r in uncached.get(risyu, [])}
            failed: set = set()
            for link in data["links"]:
                kind, title = split_link_text(link["text"])
                if (kind in SKIP_KINDS or "execJugyoWeb" in link["href"] or "未提出" not in link["status"]
                        or norm(title) not in want):
                    continue
                try:
                    info = read_dialog(lec, link["href"], title)
                except Exception as e:
                    problems.append({"subject": g["name"], "reason": f"課題 {title} の詳細を読めなかった ({type(e).__name__})"})
                    log(f"詳細を読めなかった: {g['name']} {title} {e}")
                    failed.add(norm(title))
                    continue
                finally:
                    lec.wait_for_timeout(700)
                s = parse_dt(info["start"])
                for r in uncached[risyu]:
                    rs = parse_dt(r["start"])
                    if norm(r["title"]) == norm(title) and (not s or not rs or rs.date() == s.date()):
                        details[dkey(r)] = {"start": info["start"], "end": info["end"], "url": info["url"],
                                            "lecture_no": link["lecture_no"], "id": link_id(link["href"]),
                                            "read_at": now.isoformat(timespec="seconds")}
                        break
            for r in uncached.get(risyu, []):  # 授業明細に無かった課題も覚えて、毎回は開かない
                if dkey(r) not in details or details[dkey(r)].get("none"):
                    details[dkey(r)] = {"none": True, "read_at": now.isoformat(timespec="seconds"),
                                        "reason": "詳細を読めなかった" if norm(r["title"]) in failed
                                        else "授業明細にリンクが無い"}
        except Exception as e:
            problems.append({"subject": g["name"], "reason": f"講義ページを読めなかった ({type(e).__name__})"})
            log(f"講義ページを読めなかった: {g['name']} {e}")
        finally:
            lec.close()
            portal.wait_for_timeout(1000)

    # 同じ科目で同じ名前の課題が複数あるか (表示で見分けるため)
    counts: dict = {}
    for r in rows:
        counts[(r["risyu"], norm(r["title"]))] = counts.get((r["risyu"], norm(r["title"])), 0) + 1

    tasks = []
    for r in pending:
        g = by_risyu[r["risyu"]]
        nendo = int(g["nendo"])
        L = lecs.get(r["risyu"]) or {}
        d = details.get(dkey(r))
        if d and not d.get("none"):
            start, end = parse_dt(d["start"]), parse_dt(d["end"])
            source = "詳細ページ"
        else:
            start, end = parse_dt(r["start"]), parse_dt(r["end"])
            reason = L.get("unreachable") or (d or {}).get("reason") or "授業明細にリンクが無い"
            source = f"課題状況照会のみ ({reason})"
            d = None
        estimated = needs_estimate(g["name"], r["kind"], end, estimate_subjects)
        deadline = end
        idx = find_lecture(L.get("lectures") or [], nendo, d and d.get("lecture_no"), start)
        if estimated:
            guess = estimate_deadline(L.get("lectures") or [], idx, nendo)
            if guess:
                deadline = guess
                source = "推定 (次の講義の前日 23:59)"
            else:
                source += " 本当の期限が出ない可能性"
        lecture = (L.get("lectures") or [])[idx] if idx is not None else None
        # 講義日は、授業明細でその課題のリンクが載っている回の日付 (リンクが見つかった課題だけ)
        lec_day = lecture_date(lecture["date"], nendo) if lecture and d else None
        tasks.append({
            "subject": g["name"], "risyu": r["risyu"], "kind": r["kind"], "title": r["title"],
            "dup": counts[(r["risyu"], norm(r["title"]))] > 1,
            "lecture": lecture["label"] if lecture and d else None,
            "lecture_date": lec_day.isoformat() if lec_day else None,
            "start": fmt(start), "deadline": fmt(deadline), "system_end": fmt(end),
            "estimated": estimated and source.startswith("推定"), "source": source,
            "overdue": bool(deadline and deadline < now),
            "id": d.get("id") if d else None, "url": d.get("url") if d else None,
            "key": dkey(r), "ikey": ikey(r),
        })
    tasks.sort(key=lambda t: t["deadline"] or "9999")

    schedule = []
    for g in greens:
        L = lecs.get(g["risyu"]) or {}
        for l in L.get("lectures") or []:
            d = lecture_date(l["date"], int(g["nendo"]))
            text = f"{l['content']} {l['method']}"
            hits = [w for w in SCHEDULE_WORDS if w in text]
            if d and d >= today and hits:
                schedule.append({"subject": g["name"], "date": d.isoformat(), "lecture": l["label"],
                                 "content": re.sub(r"\s+", " ", l["content"])[:80]})
    schedule.sort(key=lambda s: s["date"])

    unreachable = [{"subject": g["name"], "reason": lecs[g["risyu"]]["unreachable"],
                    "checked_at": lecs[g["risyu"]]["fetched_at"][:10]}
                   for g in greens if (lecs.get(g["risyu"]) or {}).get("unreachable")]
    unreachable += problems

    counts_by_subject = {g["name"]: 0 for g in greens}
    for r in submitted:
        counts_by_subject[by_risyu[r["risyu"]]["name"]] += 1

    return {
        "fetched_at": now.strftime("%Y-%m-%d %H:%M"),
        "tasks": tasks,
        "submitted": [{"subject": by_risyu[r["risyu"]]["name"], "risyu": r["risyu"], "title": r["title"],
                       "start": fmt(parse_dt(r["start"])), "end": fmt(parse_dt(r["end"])),
                       "dup": counts[(r["risyu"], norm(r["title"]))] > 1, "key": dkey(r), "ikey": ikey(r)}
                      for r in submitted],
        "schedule": schedule,
        "timetable": timetable_days(tt, greens, lecs, [today + dt.timedelta(days=i) for i in range(7)]),
        "calendar": (tt or {}).get("calendar", {}),
        "submitted_counts": counts_by_subject,
        "subjects": [{"risyu": g["risyu"], "nendo": g["nendo"], "name": g["name"]} for g in greens],
        "unreachable": unreachable,
        "opened": [g["name"] for g in targets],
    }
